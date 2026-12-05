from contextlib import closing
from dataclasses import replace

from app.retrieval.pipeline import RetrievalConfig
from app.service import Service
from eval.compare import comparison, markdown, outcome
from eval.run_eval import EVAL_DIR, eval_settings


def test_comparison_uses_serving_defaults_tracks_evidence_and_excludes_errors(tmp_path) -> None:
    settings = eval_settings(EVAL_DIR / "smoke_corpus", "fake", "hash")
    service = Service(settings.model_copy(update={"index_dir": tmp_path / "index"}))
    service.ingest()
    report = comparison(service, EVAL_DIR / "smoke_dataset.jsonl")
    assert report["serving_arm"] == "hybrid"
    question = report["questions"][0]
    for trial in question["arms"].values():
        evidence = trial["evidence"][0]
        assert all(
            evidence[stage] for stage in ("parsed", "indexed", "candidates", "ranked", "packed")
        )
        assert outcome(trial, True) == "Needs review"
    assert question["gold_context"]["citations"][0]["text"] == question["evidence"][0]["quote"]
    assert outcome({"status": "generation_failed"}, False) == "Error"
    assert "Needs review" in markdown(report)


def test_bm25_arm_never_embeds_query(service, monkeypatch) -> None:
    def fail(_query):
        raise AssertionError("unexpected embedding call")

    monkeypatch.setattr(service.embedder, "embed_query", fail)
    config = replace(RetrievalConfig.from_settings(service.settings), bm25_only=True)
    result = service.retriever.retrieve("dbt", config)
    assert "vector" not in result.stages


def evidence_dataset(tmp_path, corpus, *, source, quote, **evidence):
    import json

    revision = "a" * 40
    (corpus / ".source.json").write_text(json.dumps({"revision": revision}))
    case = {
        "schema_version": 1,
        "id": "m3-example",
        "group_id": "m3-example",
        "split": "dev",
        "tags": ["factual"],
        "language": "en",
        "question": "Where is the required evidence?",
        "answerability": "answerable",
        "required_claims": [{"id": "fact", "text": quote}],
        "evidence": [
            {
                "id": "source",
                "path": source,
                "revision": revision,
                "quote": quote,
                "claim_ids": ["fact"],
                **evidence,
            }
        ],
        "evidence_sets": [["source"]],
        "label_review": {"status": "approved", "author": "author", "reviewer": "reviewer"},
    }
    dataset = tmp_path / "evidence.jsonl"
    dataset.write_text(json.dumps(case) + "\n")
    return dataset


def test_ingestion_audit_cli_checks_published_payloads_and_pruned_pages(
    tmp_path, corpus, monkeypatch
):
    import json
    import shutil
    import sys

    import pytest
    from eval.compare import main

    workdir = tmp_path / "comparison"
    previous = tmp_path / "previous"
    index = workdir / "fake"
    settings = eval_settings(corpus, "fake", "hash", embedding_model="hash").model_copy(
        update={"index_dir": index}
    )
    snippets = corpus / ".snippets"
    snippets.mkdir()
    quote = "A snippet supplies the required evidence."
    (snippets / "_evidence.md").write_text(quote)
    page = corpus / "page.md"
    page.write_text(
        "import Evidence from '/snippets/\\_evidence.md';\n"
        f"import Gap from '/snippets/_gap.md';\n\n## Rules\n\n{quote}\n\n<Evidence />\n\n<Gap />"
    )
    dataset = evidence_dataset(
        tmp_path,
        corpus,
        source="page.md",
        quote=quote,
        heading=["Rules"],
        snippet_path=".snippets/_evidence.md",
    )
    gaps = tmp_path / "gaps.json"
    gaps.write_text(
        json.dumps(
            {
                "revision": "a" * 40,
                "missing_includes": [
                    {"page": "page.md", "target": "_gap.md", "disposition": "Reviewed upstream gap"}
                ],
            }
        )
    )
    report = tmp_path / "report.json"
    with closing(Service(settings)) as service:
        service.ingest()
        shutil.copytree(index, previous)
        (corpus / "build/tests.md").unlink()
        stats = service.ingest()
    assert stats.docs_removed == 1
    archive = index / "index.npz"
    candidate = archive.read_bytes()
    original = (previous / "index.npz").read_bytes()
    command = [
        "compare",
        "--offline",
        "--workdir",
        str(workdir),
        "--corpus",
        str(corpus),
        "--audit-ingestion",
        str(dataset),
        "--previous-index",
        str(previous),
        "--out",
        str(report),
    ]
    monkeypatch.setenv("RAG_LLM_PROVIDER", "invalid-serving-provider")
    monkeypatch.setattr(sys, "argv", command)
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 1
    assert json.loads(report.read_text())["failures"][0]["reason"] == "undispositioned_include"
    monkeypatch.setattr(sys, "argv", [*command, "--include-gaps", str(gaps)])
    main()
    results = json.loads(report.read_text())
    assert results["passed"]
    assert results["counts"]["page_operations"] == {"unchanged": 2, "pruned": 1}
    assert results["counts"]["page_outcomes"]["empty"] == 1
    assert results["evidence"][0]["origin"] == ".snippets/_evidence.md"
    assert results["evidence"][0]["source_text"] == quote
    assert results["evidence"][0]["ids"]

    page.write_text(page.read_text().replace("<Evidence />", quote))
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 1
    failures = json.loads(report.read_text())["failures"]
    assert any(failure["reason"] == "snippet_origin_unresolved" for failure in failures)
    assert archive.read_bytes() == candidate
    assert (previous / "index.npz").read_bytes() == original

    data = json.loads(dataset.read_text())
    dataset.write_text(json.dumps({**data, "split": "test"}) + "\n")
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 2


def test_ingestion_audit_explains_dedup_at_the_labeled_heading(settings, tmp_path):
    from eval.ingestion import audit_ingestion

    corpus = settings.corpus_dir
    quote = "Only this exact passage can support the answer."
    (corpus / "duplicate.md").write_text(
        f"## Other scope\n\n{quote}\n\n## Required scope\n\n{quote}"
    )
    (corpus / "zero-kept.md").write_text("Was this page helpful?")
    dataset = evidence_dataset(
        tmp_path, corpus, source="duplicate.md", quote=quote, heading=["Required scope"]
    )
    with closing(Service(settings)) as service:
        service.ingest()
    audit = audit_ingestion(settings, [dataset])
    assert not audit["passed"]
    assert audit["counts"]["page_outcomes"]["zero_kept"] == 1
    assert audit["counts"]["dropped_chunks"] == {"duplicate": 1, "boilerplate": 1}
    assert audit["counts"]["parsed_spans"] == 1
    span = audit["evidence"][0]
    assert span["resolution"] == "quality_drop"
    assert list(span["quality_drops"].values()) == ["duplicate"]
    assert span["ids"] == []


def test_fifth_arm_reports_failed_scoring_and_preserves_four_controls(tmp_path):
    from app.providers import RerankError
    from eval.metrics import summarize

    class Unavailable:
        def __init__(self):
            self.last_stats = {}

        def rerank(self, query, passages):
            raise RerankError("worker_unavailable")

    service = Service(
        eval_settings(EVAL_DIR / "smoke_corpus", "fake", "hash").model_copy(
            update={"index_dir": tmp_path / "index"}
        )
    )
    with closing(service):
        service.ingest()
        base = comparison(service, EVAL_DIR / "smoke_dataset.jsonl")
        report = comparison(service, EVAL_DIR / "smoke_dataset.jsonl", scorer=Unavailable())
    assert base["serving_arm"] == report["serving_arm"] == "hybrid"
    for incumbent, tested in zip(base["questions"], report["questions"], strict=True):
        for name, arm in incumbent["arms"].items():
            assert tested["arms"][name]["stage_ids"] == arm["stage_ids"]
        fallback = tested["arms"]["hybrid_neural"]
        assert fallback["answer"] == tested["arms"]["hybrid"]["answer"]
        assert (
            fallback["stage_ids"]["rerank_input"]
            == tested["arms"]["hybrid_rerank"]["stage_ids"]["rerank_input"]
        )
        assert fallback["diagnostics"]["fallbacks"] == ["worker_unavailable"]
    metrics = summarize(report)["overall"]["hybrid_neural"]
    assert metrics["scorer_fallbacks"] == {"worker_unavailable": len(report["questions"])}


def test_exact_archive_mode_rejects_output_inside_archive(tmp_path, monkeypatch):
    import hashlib
    import sys

    import pytest
    from eval.compare import main

    workdir = tmp_path / "comparison"
    archive_dir = workdir / "fake"
    archive_dir.mkdir(parents=True)
    archive = archive_dir / "index.npz"
    original = b"protected archive"
    archive.write_bytes(original)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "compare",
            "--offline",
            "--workdir",
            str(workdir),
            "--corpus",
            str(EVAL_DIR / "smoke_corpus"),
            "--dataset",
            str(EVAL_DIR / "smoke_dataset.jsonl"),
            "--reuse-archive-sha256",
            hashlib.sha256(original).hexdigest(),
            "--out",
            str(archive),
        ],
    )
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 2
    assert archive.read_bytes() == original


def test_fused_evidence_survives_single_branch_miss(tmp_path, monkeypatch):
    settings = eval_settings(EVAL_DIR / "smoke_corpus", "fake", "hash").model_copy(
        update={"index_dir": tmp_path / "index"}
    )
    with closing(Service(settings)) as service:
        service.ingest()
        monkeypatch.setattr(service.retriever.store, "search", lambda *args, **kwargs: [])
        report = comparison(service, EVAL_DIR / "smoke_dataset.jsonl")
    item = report["questions"][0]["arms"]["hybrid"]["evidence"][0]
    assert item["bm25"] and not item["dense"]
    assert item["candidates"] and item["cited"]
    assert item["first_loss"] is None
