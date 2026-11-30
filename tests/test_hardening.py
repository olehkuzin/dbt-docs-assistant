"""Regression coverage for audit failures, with offline providers and isolated data."""

from __future__ import annotations

import json
import multiprocessing
import shutil
from pathlib import Path
from unittest.mock import patch

import httpx
import numpy as np
import pytest
from app.config import Settings, load_env_file
from app.generation.generator import Generator, build_context, parse_response
from app.ingestion.chunker import _fence_state_flags, chunk_document
from app.ingestion.parser import _slug_from_path, clean_markdown, discover_docs, parse_file
from app.locking import BusyError, deadline, process_lock
from app.models import Chunk, ScoredChunk
from app.observability.tracing import Tracer, TraceRecord
from app.providers import FakeLLM
from app.retrieval.hybrid import BM25Index
from app.retrieval.store import LocalVectorStore, QdrantVectorStore
from app.service import Service
from eval.run_eval import (
    DEFAULT_VARIANTS,
    EvalQuestion,
    QuestionResult,
    _aggregate,
    eval_settings,
    run_variant,
)
from eval.run_eval import main as eval_main
from scripts.publish_corpus import publish


def test_unavailable_corpus_never_prunes(service: Service, settings: Settings) -> None:
    before = (settings.index_dir / "index.npz").read_bytes()
    shutil.rmtree(settings.corpus_dir)
    with pytest.raises(OSError, match="unavailable"):
        service.ingest()
    assert (settings.index_dir / "index.npz").read_bytes() == before
    assert service.store.count() > 0


def test_empty_discovery_never_prunes(service: Service, settings: Settings) -> None:
    before = service.store.count()
    with (
        patch("app.ingestion.indexer.discover_docs", return_value=[]),
        pytest.raises(OSError, match="refusing to prune"),
    ):
        service.ingest()
    assert service.store.count() == before


def test_unreadable_document_preserves_entire_commit(service: Service, settings: Settings) -> None:
    archive = settings.index_dir / "index.npz"
    before = archive.read_bytes()
    with (
        patch("app.ingestion.indexer.parse_file", side_effect=OSError("unreadable")),
        pytest.raises(OSError, match="left unchanged"),
    ):
        service.ingest()
    assert archive.read_bytes() == before


def test_disk_failure_preserves_live_vector_and_lexical_pair(
    service: Service, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    old_chunks = service.store.all_chunks()
    before = (settings.index_dir / "index.npz").read_bytes()
    (settings.corpus_dir / "build/models.md").write_text("# Replacement\n\nNew beta data. " * 20)
    original = Path.replace

    def fail_publication(source: Path, target: Path) -> Path:
        if source.name.startswith(".index-"):
            raise OSError("disk failure")
        return original(source, target)

    monkeypatch.setattr(Path, "replace", fail_publication)
    with pytest.raises(OSError, match="disk failure"):
        service.ingest()
    assert service.store.all_chunks() == old_chunks
    assert service.retriever.store.all_chunks() == old_chunks
    assert (settings.index_dir / "index.npz").read_bytes() == before
    assert not list(settings.index_dir.glob("*.tmp"))


def test_missing_archive_rebuilds_without_force(service: Service, settings: Settings) -> None:
    (settings.index_dir / "index.npz").unlink()
    other = Service(settings)
    stats = other.ingest()
    assert stats.docs_changed > 0
    assert other.store.count() > 0


def test_metadata_and_chunk_config_invalidate(service: Service, settings: Settings) -> None:
    path = settings.corpus_dir / "build/models.md"
    path.write_text(path.read_text().replace("About dbt models", "Updated title"))
    assert service.ingest().docs_changed == 1
    assert any(c.title == "Updated title" for c in service.store.all_chunks())
    settings.chunk_strategy = "fixed"
    settings.chunk_max_chars = 64
    settings.chunk_overlap_chars = 10
    assert service.ingest().docs_changed == 2
    assert all(len(c.text) <= 64 for c in service.store.all_chunks())


def test_other_worker_refreshes_without_restart(service: Service, settings: Settings) -> None:
    other = Service(settings)
    before = other.retriever.store.all_chunks()
    (settings.corpus_dir / "build/models.md").write_text(
        "# Beta\n\nBeta replacement content. " * 20
    )
    service.ingest()
    reader = other._reader()
    assert reader.store.all_chunks() != before
    assert reader.store.all_chunks() == service.store.all_chunks()
    assert reader.bm25.search("Beta", 1)


def _hold_lock(path: str, ready: object, release: object) -> None:
    with process_lock(Path(path)):
        ready.set()  # type: ignore[attr-defined]
        release.wait(10)  # type: ignore[attr-defined]


def test_writer_lock_applies_across_processes(service: Service, settings: Settings) -> None:
    context = multiprocessing.get_context("spawn")
    ready, release = context.Event(), context.Event()
    process = context.Process(
        target=_hold_lock, args=(str(settings.index_dir) + ".lock", ready, release)
    )
    process.start()
    try:
        assert ready.wait(5)
        with pytest.raises(BusyError):
            service.ingest()
    finally:
        release.set()
        process.join(5)
        if process.is_alive():
            process.terminate()
    assert process.exitcode == 0


@pytest.mark.parametrize("corruption", ["empty", "schema", "missing_state", "nan", "manifest"])
def test_corruption_is_preserved_and_repairable(
    service: Service, settings: Settings, corruption: str
) -> None:
    path = settings.index_dir / "index.npz"
    with np.load(path, allow_pickle=False) as data:
        vectors = data["vectors"].copy()
        state = json.loads(data["state"].tobytes())
    if corruption == "empty":
        path.write_bytes(b"")
    elif corruption == "missing_state":
        np.savez(path, vectors=vectors)
    else:
        if corruption == "schema":
            state["payloads"][0] = {}
        elif corruption == "nan":
            vectors[0, 0] = np.nan
        else:
            state["manifest"] = {"docs": [{"doc_id": 5}]}
        np.savez(
            path, vectors=vectors, state=np.frombuffer(json.dumps(state).encode(), dtype=np.uint8)
        )
    broken = path.read_bytes()
    recovered = Service(settings)
    assert recovered.store.count() == 0
    assert recovered.store.quarantined_to.read_bytes() == broken
    recovered.ingest()
    assert recovered.store.count() > 0


def test_quarantine_rename_failure_never_deletes(service: Service, settings: Settings) -> None:
    path = settings.index_dir / "index.npz"
    path.write_bytes(b"corrupt")
    with patch.object(Path, "rename", side_effect=OSError("rename denied")), pytest.raises(OSError):
        Service(settings)
    assert path.read_bytes() == b"corrupt"


@pytest.mark.parametrize(
    "payload",
    [
        {"found": "false", "answer": "x [c1]", "citations": ["c1"]},
        {"found": True, "answer": {"x": "y"}, "citations": ["c1"]},
        {"found": True, "answer": "x [c1]", "citations": 1},
        {"found": True, "answer": "x [c1]", "citations": ["c1"], "confidence": float("nan")},
    ],
)
def test_malformed_model_schema_abstains(payload: dict[str, object]) -> None:
    chunk = ScoredChunk(Chunk("id", "text", "doc", "doc.md", "Title", "Section"), 1)
    _, lookup = build_context([chunk])
    result, error = parse_response(json.dumps(payload), lookup, "strict")
    assert not result.found
    assert result.answer == ""
    assert error == "invalid_schema"


@pytest.mark.parametrize(
    "answer,citations,error",
    [
        ("x [c999]", ["c1", "c999"], "citation_unknown"),
        ("x [c1]", ["c1", "c2"], "citation_unsupported"),
        ("text [c1]\n\nUncited claim.", ["c1"], "citation_uncovered"),
    ],
)
def test_strict_citation_integrity(answer: str, citations: list[str], error: str) -> None:
    chunks = [ScoredChunk(Chunk(str(i), "text", "doc", "d", "Title", "S"), 1) for i in range(2)]
    _, lookup = build_context(chunks)
    result, actual = parse_response(
        json.dumps({"found": True, "answer": answer, "citations": citations}), lookup, "strict"
    )
    assert actual == error
    assert not result.found and not result.answer


def test_prompt_budget_is_enforced(settings: Settings) -> None:
    class Capture(FakeLLM):
        def complete(self, *, system: str, user: str, max_tokens: int) -> tuple[str, int, int]:
            assert len((system + user).encode()) <= settings.max_context_tokens
            return super().complete(system=system, user=user, max_tokens=max_tokens)

    settings.max_context_tokens = 1800
    chunks = [
        ScoredChunk(Chunk(str(i), "é" * 500, "d", "p", "Title", "Section"), 1) for i in range(20)
    ]
    Generator(Capture(), settings).generate("question", chunks)


def test_code_examples_are_unchanged() -> None:
    source = (
        "Intro <Tabs>text</Tabs> and `<Table>`.\n\n````sql\nselect '<Table>';\n```\n# code\n````"
    )
    cleaned = clean_markdown(source)
    assert "`<Table>`" in cleaned
    assert "select '<Table>';" in cleaned
    assert "<Tabs>" not in cleaned
    assert _fence_state_flags(["````sql", "```", "# code", "````", "# heading"]) == [True] * 4 + [
        False
    ]


def test_all_chunk_offsets_are_exact(settings: Settings) -> None:
    for path in discover_docs(settings.corpus_dir):
        doc = parse_file(path, settings.corpus_dir)
        if doc:
            for chunk in chunk_document(doc, settings):
                assert doc.text[chunk.char_start : chunk.char_end] == chunk.text


def test_document_ids_are_collision_resistant() -> None:
    names = ["a/b.md", "a__b.md", "a/b.mdx", "a b.md", "a-b.md"]
    assert len({_slug_from_path(n) for n in names}) == len(names)


def test_short_documents_remain_searchable(service: Service, settings: Settings) -> None:
    (settings.corpus_dir / "tiny.md").write_text("A concise configuration value.")
    service.ingest()
    assert any(c.doc_path == "tiny.md" for c in service.store.all_chunks())


def test_filter_is_applied_before_lexical_cutoff(service: Service) -> None:
    chunks = [
        Chunk(str(i), "alpha " * (50 - i), str(i), "p", "Title", "Section") for i in range(21)
    ]
    bm25 = BM25Index()
    bm25.build(chunks)
    allowed = bm25.search("alpha", 21)[-1].chunk.doc_id
    assert bm25.search("alpha", 1, [allowed])[0].chunk.doc_id == allowed
    assert service.retriever.retrieve("models", doc_ids=[]).chunks == []


def test_eval_ignores_all_environment_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RAG_VECTOR_STORE", "qdrant")
    monkeypatch.setenv("RAG_CHUNK_MAX_CHARS", "32")
    monkeypatch.setenv("RAG_CHUNK_OVERLAP_CHARS", "999")
    settings = eval_settings(Path("c"), "fake", "hash")
    assert settings.vector_store == "local" and settings.chunk_max_chars == 1800


def test_eval_cutoff_and_rejected_answer_scoring(service: Service) -> None:
    service.generator.llm = FakeLLM(answer='{"found":true,"answer":"model","citations":[]}')
    question = EvalQuestion("x", "lookup", "model", "model", ["build/models.md"], ["model"], True)
    with patch.object(service, "ask", wraps=service.ask) as ask:
        report = run_variant(service, DEFAULT_VARIANTS[-1], [question], 1)
    assert ask.call_args.kwargs["config"].top_k == 1
    assert report.results[0].f1 == 0 and report.results[0].keywords == 0
    assert report.results[0].answer == ""
    assert report.to_dict()["results"][0]["error"]


def test_eval_failure_is_not_abstention() -> None:
    report = _aggregate(
        DEFAULT_VARIANTS[-1],
        [QuestionResult("x", "unanswerable", False, False, error="provider failed")],
        5,
    )
    assert report.metrics["abstention_rate_unanswerable"] == 0
    assert report.metrics["availability"] == 0


def test_eval_quality_gate_returns_failure(tmp_path: Path) -> None:
    code = eval_main(
        [
            "--corpus",
            "eval/smoke_corpus",
            "--dataset",
            "eval/smoke_dataset.jsonl",
            "--workdir",
            str(tmp_path / "index"),
            "--out",
            str(tmp_path / "reports"),
            "--min-hit",
            "1",
            "--k",
            "1",
        ]
    )
    assert code == 0
    with patch("app.providers.FakeLLM.complete", side_effect=RuntimeError("offline failure")):
        code = eval_main(
            [
                "--corpus",
                "eval/smoke_corpus",
                "--dataset",
                "eval/smoke_dataset.jsonl",
                "--workdir",
                str(tmp_path / "index"),
                "--out",
                str(tmp_path / "errors"),
            ]
        )
    assert code == 1


def test_logging_failure_is_nonfatal_and_content_is_redacted(tmp_path: Path) -> None:
    tracer = Tracer(tmp_path / "traces.jsonl")
    record = TraceRecord("id", "private question", "private answer", True, "strict")
    with patch.object(Path, "open", side_effect=OSError("disk failure")):
        tracer.record(record)
    assert tracer.dropped_logs == 1
    assert tracer.recent()[0].question == "[redacted]"
    assert tracer.recent(0) == []


def test_trace_retention_is_bounded(tmp_path: Path) -> None:
    tracer = Tracer(tmp_path / "traces.jsonl", max_bytes=2048, backups=2)
    for i in range(30):
        tracer.record(TraceRecord(str(i), "q", "a", True, "strict"))
    files = list(tmp_path.glob("*.jsonl*"))
    assert len(files) <= 3
    assert all(p.stat().st_size <= 2048 for p in files)


def test_corpus_refresh_removes_deleted_upstream_files(tmp_path: Path) -> None:
    source, dest = tmp_path / "source", tmp_path / "dest"
    source.mkdir()
    dest.mkdir()
    (source / "new.md").write_text("New content")
    (dest / "removed.md").write_text("Stale content")
    publish(source, dest, "a" * 40)
    assert not (dest / "removed.md").exists()
    assert (dest / "new.md").exists()
    assert json.loads((dest / ".source.json").read_text())["revision"] == "a" * 40


def test_dotenv_uses_standard_quoting(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("AUDIT_PROVIDER_KEY", raising=False)
    source = tmp_path / ".env"
    source.write_text('export AUDIT_PROVIDER_KEY="quoted # value"\n')
    load_env_file(source)
    import os

    assert os.environ["AUDIT_PROVIDER_KEY"] == "quoted # value"


def test_deadline_is_checked_between_retries() -> None:
    from app.locking import remaining_seconds

    with deadline(-1), pytest.raises(TimeoutError):
        remaining_seconds()


def test_cli_never_prints_rejected_answers(
    service: Service, capsys: pytest.CaptureFixture[str]
) -> None:
    from app.generation.generator import GenerationResult
    from scripts.ingest_cli import main

    trace = TraceRecord("id", "q", "", False, "strict")
    with (
        patch("scripts.ingest_cli.Service", return_value=service),
        patch.object(
            service, "ask", return_value=(GenerationResult("rejected text", False), trace)
        ),
    ):
        assert main(["ask", "model"]) == 0
    assert "rejected text" not in capsys.readouterr().out


def test_qdrant_stages_before_publication_and_uses_query_api(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    collections: dict[str, list[dict[str, object]]] = {}
    calls: list[str] = []
    fail = False

    def handle(request: httpx.Request) -> httpx.Response:
        route = request.url.path
        name = route.split("/")[2]
        calls.append(route)
        body = json.loads(request.content) if request.content else {}
        if request.method == "DELETE":
            collections.pop(name, None)
            result = True
        elif route.endswith("/points/query"):
            assert body["filter"]["must"][0]["match"]["any"] == ["d"]
            result = {"points": [{"payload": p["payload"], "score": 1} for p in collections[name]]}
        elif route.endswith("/points/count"):
            result = {"count": len(collections[name])}
        elif route.endswith("/points"):
            if fail:
                return httpx.Response(503, json={"status": "unavailable"})
            collections[name].extend(body["points"])
            result = {"status": "completed"}
        else:
            assert body["vectors"]["size"] == 2
            collections[name] = []
            result = True
        return httpx.Response(200, json={"result": result})

    store = QdrantVectorStore("http://qdrant.test", "docs", 2, tmp_path / "index", "hash:v2", "key")
    store._clients["client"] = httpx.Client(
        base_url="http://qdrant.test", transport=httpx.MockTransport(handle)
    )
    store.upsert(
        [Chunk("id", "old", "d", "d.md", "Title", "Section")], np.array([[1, 0]], np.float32)
    )
    store.save()
    old = store.snapshot()
    archive = (store.path / "index.npz").read_bytes()
    candidate = store.snapshot()
    candidate.replace_docs(
        ["d"],
        [Chunk("new", "new", "d", "d.md", "Title", "Section")],
        np.array([[0, 1]], np.float32),
    )
    fail = True
    with pytest.raises(httpx.HTTPStatusError):
        candidate.save()
    assert (store.path / "index.npz").read_bytes() == archive
    assert old.search(np.array([1, 0]), 1, ["d"])[0].chunk.text == "old"
    assert calls[-1].endswith("/points/query")
    assert len(collections) == 1
    store.close()


def test_strict_mode_rejects_fabrication_with_a_valid_citation() -> None:
    chunk = ScoredChunk(Chunk("id", "Models transform data.", "d", "p", "Title", "Section"), 1)
    _, lookup = build_context([chunk])
    result, error = parse_response(
        '{"found":true,"answer":"Completely invented claim. [c1]","citations":["c1"]}',
        lookup,
        "strict",
    )
    assert error == "citation_unsupported" and not result.found
    assert not result.answer


def test_partial_directory_discovery_aborts_on_errors(settings: Settings) -> None:
    def fail_walk(*args: object, **kwargs: object) -> list[object]:
        kwargs["onerror"](PermissionError("directory unavailable"))
        return []

    with (
        patch("app.ingestion.parser.os.walk", side_effect=fail_walk),
        pytest.raises(PermissionError),
    ):
        discover_docs(settings.corpus_dir)


def test_symlink_documents_are_rejected(service: Service, settings: Settings) -> None:
    (settings.corpus_dir / "alias.md").symlink_to(settings.corpus_dir / "build/models.md")
    before = (settings.index_dir / "index.npz").read_bytes()
    with pytest.raises(OSError, match="symlink"):
        service.ingest()
    assert (settings.index_dir / "index.npz").read_bytes() == before


@pytest.mark.parametrize(
    "override",
    [
        {"vector_store": "typo"},
        {"embedding_dim": 0},
        {"chunk_max_chars": 0},
        {"chunk_overlap_chars": 1800},
        {"default_top_k": 0},
        {"rrf_k": 0},
        {"api_key": "short"},
        {"requests_per_minute": 0},
    ],
)
def test_invalid_settings_fail_at_startup(override: dict[str, object]) -> None:
    from pydantic import ValidationError

    values = {
        name: field.get_default(call_default_factory=True)
        for name, field in Settings.model_fields.items()
    }
    values.update(override)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **values)


def test_streaming_provider_read_checks_deadline(monkeypatch: pytest.MonkeyPatch) -> None:
    from contextlib import contextmanager

    from app.locking import remaining_seconds
    from app.providers import _bounded_post

    class Stream:
        status_code = 200
        headers = httpx.Headers()
        request = httpx.Request("POST", "https://provider.test")

        def iter_bytes(self):
            yield b"{"
            import time

            time.sleep(0.07)
            yield b"}"
            remaining_seconds()

    @contextmanager
    def response(*args: object, **kwargs: object):
        yield Stream()

    monkeypatch.setattr(httpx, "stream", response)
    with deadline(0.05), pytest.raises(TimeoutError):
        _bounded_post("https://provider.test", {}, {})


def test_reader_does_not_quarantine_a_concurrent_repair(
    service: Service, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    archive = settings.index_dir / "index.npz"
    valid = archive.read_bytes()
    archive.write_bytes(b"broken")
    reader = LocalVectorStore(
        settings.index_dir, settings.embedding_dim, embedding_id="hash:" + settings.embedding_model
    )
    quarantine = reader._quarantine

    def repair_before_quarantine(*args: object, **kwargs: object) -> bool:
        replacement = settings.index_dir / "repair.npz"
        replacement.write_bytes(valid)
        replacement.replace(archive)
        return quarantine(*args, **kwargs)

    monkeypatch.setattr(reader, "_quarantine", repair_before_quarantine)
    reader.load()
    assert reader.count() > 0
    assert reader.quarantined_reason is None
    assert archive.read_bytes() == valid
