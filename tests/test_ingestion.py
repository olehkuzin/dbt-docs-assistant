"""Ingestion: parsing, cleaning, chunking, quality checks, incremental behaviour."""

from __future__ import annotations

from pathlib import Path

import pytest
from app.config import Settings
from app.ingestion.chunker import chunk_document
from app.ingestion.parser import IncludeOutcome, clean_markdown, discover_docs, parse_file
from app.ingestion.quality import check_chunks
from app.service import Service


def test_clean_strips_mdx_and_keeps_prose() -> None:
    raw = (
        "import Tabs from '@theme/Tabs';\n"
        "{/* hidden comment */}\n"
        'Use <Constant name="core" /> for Core.\n'
        ":::note\n"
        "Read &mdash; then run.\n"
    )
    cleaned = clean_markdown(raw)
    assert "import Tabs" not in cleaned
    assert "hidden comment" not in cleaned
    assert "<Constant" not in cleaned
    assert ":::" not in cleaned
    assert "—" in cleaned
    assert "for Core." in cleaned


def test_parse_extracts_frontmatter(corpus: Path) -> None:
    doc = parse_file(corpus / "build" / "models.md", corpus)
    assert doc is not None
    assert doc.title == "About dbt models"
    assert doc.metadata["description"] == "Models transform data."
    assert doc.content_hash


def test_discover_ignores_empty_doc(corpus: Path) -> None:
    files = discover_docs(corpus)
    assert len(files) == 3
    empty = parse_file(corpus / "empty.md", corpus)
    assert empty is None  # whitespace-only body is not indexable


def test_chunk_respects_heading_structure(corpus: Path, settings: Settings) -> None:
    doc = parse_file(corpus / "build" / "models.md", corpus)
    assert doc is not None
    chunks = chunk_document(doc, settings)
    sections = {c.section for c in chunks}
    assert "How models run" in sections
    assert "Incremental models" in sections
    # heading path should nest
    incr = next(c for c in chunks if c.section == "Incremental models")
    assert incr.heading_path[-1] == "Incremental models"
    assert all(c.doc_id == doc.doc_id for c in chunks)


def test_chunk_ids_are_unique_and_stable(corpus: Path, settings: Settings) -> None:
    doc = parse_file(corpus / "build" / "models.md", corpus)
    assert doc is not None
    first = chunk_document(doc, settings)
    second = chunk_document(doc, settings)
    assert [c.chunk_id for c in first] == [c.chunk_id for c in second]
    assert len({c.chunk_id for c in first}) == len(first)


def test_chunker_splits_oversized_section(tmp_path: Path, settings: Settings) -> None:
    body = "## Long section\n\n" + "\n\n".join(f"Paragraph {i} " + "word " * 40 for i in range(30))
    path = tmp_path / "long.md"
    path.write_text(f"---\ntitle: Long\n---\n\n{body}", encoding="utf-8")
    doc = parse_file(path, tmp_path)
    assert doc is not None
    chunks = chunk_document(doc, settings)
    assert len(chunks) > 1
    assert all(len(c.text) <= settings.chunk_max_chars * 1.5 for c in chunks)


def test_quality_drops_short_and_duplicates(corpus: Path, settings: Settings) -> None:
    doc = parse_file(corpus / "build" / "models.md", corpus)
    assert doc is not None
    chunks = chunk_document(doc, settings)
    # duplicate one chunk verbatim
    from dataclasses import replace

    dup = replace(chunks[0], chunk_id="dup-1")
    kept, report = check_chunks([*chunks, dup], settings)
    assert len(kept) == len(chunks)
    assert report.reasons().get("duplicate") == 1


def test_quality_flags_missing_metadata(corpus: Path, settings: Settings) -> None:
    from dataclasses import replace

    doc = parse_file(corpus / "build" / "models.md", corpus)
    assert doc is not None
    chunks = chunk_document(doc, settings)
    broken = replace(chunks[0], chunk_id="broken", title="")
    kept, report = check_chunks([broken], settings)
    assert kept == []
    assert report.reasons().get("missing_metadata") == 1


def test_incremental_skips_unchanged(service: Service) -> None:
    # the fixture already ran a forced ingest, so everything is up to date
    before = service.store.count()
    second = service.ingest()
    assert second.docs_changed == 0
    assert second.chunks_written == 0
    assert second.docs_skipped == second.docs_seen - second.docs_empty
    assert service.store.count() == before


def test_forced_ingest_reprocesses_everything(service: Service) -> None:
    stats = service.ingest(force=True)
    assert stats.docs_changed == stats.docs_seen - stats.docs_empty
    assert stats.chunks_written > 0


def test_incremental_reprocesses_changed_doc(service: Service, settings: Settings) -> None:
    original = service.store.count()
    target = settings.corpus_dir / "build" / "tests.md"
    target.write_text(
        "---\ntitle: About data tests\n---\n\nCompletely different content about `dbt test` "
        "and singular tests stored in the tests directory.\n",
        encoding="utf-8",
    )
    stats = service.ingest()
    assert stats.docs_changed == 1
    assert stats.docs_skipped == stats.docs_seen - stats.docs_empty - 1
    # old chunks for that doc must be gone, not duplicated
    texts = [c.text for c in service.store.all_chunks()]
    assert not any("Generic tests" in t for t in texts)
    assert service.store.count() <= original + 2


def test_doc_with_no_valid_chunks_still_converges(settings: Settings) -> None:
    """A doc whose chunks are all rejected must not be reprocessed every run.

    Regression test: incremental state used to be derived from stored chunks, so
    zero-chunk documents were re-parsed forever.
    """
    # a doc under chunk_min_chars -> all chunks dropped by QC
    tiny = settings.corpus_dir / "tiny.md"
    tiny.write_text("---\ntitle: Tiny\n---\n\nhi\n", encoding="utf-8")

    svc = Service(settings)
    first = svc.ingest()
    assert first.docs_changed >= 1

    second = svc.ingest()
    assert second.docs_changed == 0
    assert second.docs_skipped == second.docs_seen - second.docs_empty


def test_deleted_doc_is_pruned_from_index(service: Service, settings: Settings) -> None:
    victim = settings.corpus_dir / "build" / "tests.md"
    doc_id = parse_file(victim, settings.corpus_dir).doc_id  # type: ignore[union-attr]
    assert any(c.doc_id == doc_id for c in service.store.all_chunks())

    victim.unlink()
    stats = service.ingest()
    assert stats.docs_removed == 1
    assert not any(c.doc_id == doc_id for c in service.store.all_chunks())


def test_manifest_records_zero_chunk_docs(service: Service, settings: Settings) -> None:
    from app.ingestion.manifest import Manifest

    manifest = Manifest(settings.index_dir / "manifest.json")
    manifest.load()
    assert manifest.docs
    assert all(d.chunk_count >= 0 for d in manifest.docs.values())


# --- fence awareness -------------------------------------------------------


def test_fenced_code_block_is_never_split(tmp_path: Path, settings: Settings) -> None:
    """A chunk must not start or end inside a fenced code block.

    dbt docs are full of SQL/Jinja fences with blank lines between statements;
    splitting on those boundaries produced chunks starting mid-SELECT.
    """
    sql = "\n\n".join(f"select {i} as x from t{i}" for i in range(60))
    body = f"## Section\n\nIntro.\n\n```sql\n{sql}\n```\n\nAfter.\n"
    path = tmp_path / "fence.md"
    path.write_text(f"---\ntitle: F\n---\n\n{body}", encoding="utf-8")

    doc = parse_file(path, tmp_path)
    assert doc is not None
    chunks = chunk_document(doc, settings)
    unbalanced = [c for c in chunks if c.text.count("```") % 2]
    assert unbalanced == [], f"{len(unbalanced)} chunk(s) split a code block"


def test_hash_inside_fence_is_not_a_heading(tmp_path: Path, settings: Settings) -> None:
    """`# comment` inside a bash fence must not become a section title."""
    body = (
        "## Real heading\n\nText.\n\n```bash\n# not a heading\necho hi\n```\n\n## Second\n\nTail.\n"
    )
    path = tmp_path / "hf.md"
    path.write_text(f"---\ntitle: T\n---\n\n{body}", encoding="utf-8")

    doc = parse_file(path, tmp_path)
    assert doc is not None
    chunks = chunk_document(doc, settings)
    sections = {c.section for c in chunks}
    assert sections == {"Real heading", "Second"}


def test_tilde_fences_are_respected(tmp_path: Path, settings: Settings) -> None:
    body = "## H\n\n~~~python\n# not a heading\n~~~\n\nTail.\n"
    path = tmp_path / "tf.md"
    path.write_text(f"---\ntitle: T\n---\n\n{body}", encoding="utf-8")

    doc = parse_file(path, tmp_path)
    assert doc is not None
    assert {c.section for c in chunk_document(doc, settings)} == {"H"}


def test_oversized_single_code_block_is_kept_whole(tmp_path: Path) -> None:
    """If one fence exceeds the budget, keep it intact rather than cut it."""
    settings = Settings(
        corpus_dir=tmp_path,
        index_dir=tmp_path.parent / (tmp_path.name + "-idx"),
        chunk_max_chars=200,
        chunk_min_chars=10,
        chunk_overlap_chars=20,
    )
    big = "\n".join(f"row {i}" for i in range(200))  # no blank lines -> one block
    body = f"## S\n\n```sql\n{big}\n```\n"
    path = tmp_path / "big.md"
    path.write_text(f"---\ntitle: B\n---\n\n{body}", encoding="utf-8")

    doc = parse_file(path, tmp_path)
    assert doc is not None
    chunks = chunk_document(doc, settings)
    assert len(chunks) == 1
    assert chunks[0].text.count("```") == 2


def test_env_file_is_exported_for_provider_keys(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A key placed only in .env must reach providers, which read os.environ."""
    import os

    from app.config import load_env_file

    env = tmp_path / ".env"
    env.write_text('OPENROUTER_API_KEY="abc123"  # inline comment\nOTHER=plain\n')
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("OTHER", raising=False)

    load_env_file(env)
    assert os.environ["OPENROUTER_API_KEY"] == "abc123"
    assert os.environ["OTHER"] == "plain"


def test_real_env_wins_over_env_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import os

    from app.config import load_env_file

    env = tmp_path / ".env"
    env.write_text("OPENROUTER_API_KEY=from-file\n")
    monkeypatch.setenv("OPENROUTER_API_KEY", "from-shell")
    load_env_file(env)
    assert os.environ["OPENROUTER_API_KEY"] == "from-shell"


def test_provider_failure_mid_ingest_leaves_store_and_manifest_untouched(
    service: Service, settings: Settings
) -> None:
    """Regression: a failed ingest used to delete docs from the live store before re-embedding."""
    import numpy as np
    from app.providers import ProviderError

    class FailsOnSecondCall:
        dim = settings.embedding_dim

        def __init__(self) -> None:
            self.calls = 0

        def embed_documents(self, texts: list[str]) -> np.ndarray:
            self.calls += 1
            if self.calls >= 2:
                raise ProviderError("401 from embeddings: key expired")
            return np.zeros((len(texts), self.dim), dtype=np.float32)

        def embed_query(self, text: str) -> np.ndarray:
            return np.zeros(self.dim, dtype=np.float32)

    before_ids = sorted(c.chunk_id for c in service.store.all_chunks())
    archive = settings.index_dir / "index.npz"
    before = archive.read_bytes()

    # change both docs so the second embedding call happens
    for name in ("models.md", "tests.md"):
        path = settings.corpus_dir / "build" / name
        extra = path.read_text(encoding="utf-8") + "\n\nAn extra paragraph about dbt.\n"
        path.write_text(extra, encoding="utf-8")

    service.ingestor.embedder = FailsOnSecondCall()
    with pytest.raises(ProviderError):
        service.ingest()

    assert sorted(c.chunk_id for c in service.store.all_chunks()) == before_ids
    assert archive.read_bytes() == before


def test_imported_snippet_reaches_generation(tmp_path) -> None:
    from app.generation.generator import build_prompt
    from app.ingestion.parser import discover_docs, parse_file
    from app.models import ScoredChunk

    root = tmp_path / "corpus"
    snippets = root / ".snippets"
    snippets.mkdir(parents=True)
    source = snippets / "_predicate.md"
    source.write_text("Only the predicate sapphire limits the scan.")
    page = root / "models.md"
    page.write_text(
        "import Predicate from '/snippets/_predicate.md';\n\n# Models\n\n"
        "<Predicate />\n\n`<Predicate />`"
    )
    assert discover_docs(root) == [page]
    doc = parse_file(page, root)
    assert doc and "`<Predicate />`" in doc.text
    chunks = chunk_document(doc, Settings())
    _, prompt, _ = build_prompt(
        "Which predicate limits the scan?", [ScoredChunk(c, 1) for c in chunks], "grounded"
    )
    assert "Only the predicate sapphire limits the scan." in prompt
    assert chunks[0].metadata["parent_page_snippets"] == ["_predicate.md"]
    source.write_text("Only the predicate ruby limits the scan.")
    changed = parse_file(page, root)
    assert changed and changed.content_hash != doc.content_hash


def test_unresolved_snippet_only_page_is_counted(settings) -> None:
    (settings.corpus_dir / "snippet-only.md").write_text(
        "import Missing from '/snippets/_missing.md';\n\n<Missing />"
    )
    assert Service(settings).ingest().summary()["unresolved_snippets"] == 1


def test_escaped_nested_includes_track_exact_occurrences_and_preserve_markdown(
    tmp_path: Path,
) -> None:
    snippets = tmp_path / ".snippets"
    snippets.mkdir()
    (snippets / "_table.md").write_text(
        "import Body from '/snippets/_body.md';\n\n"
        "| Key | Value |\n| --- | --- |\n| x | y |\n\n<Body />"
    )
    body = "Read the admonition body.\n\n```sql\nselect 1\n```"
    (snippets / "_body.md").write_text(f":::note\n{body}\n:::")
    page = tmp_path / "models.md"
    page.write_text(
        "import Table from '/snippets/\\_table.md';\n"
        "import Unused from '/snippets/_unused.md';\n\n"
        "# Models\n\n`<Table />` stays literal.\n\n<Table />\n\n<Table />"
    )
    outcomes: list[IncludeOutcome] = []
    doc = parse_file(page, tmp_path, outcomes=outcomes)
    assert doc is not None
    assert doc == parse_file(page, tmp_path)
    assert doc.metadata["included_snippets"] == ["_body.md", "_table.md"]
    assert doc.text.count("| x | y |") == doc.text.count(body) == 2
    assert "`<Table />`" in doc.text
    assert outcomes[-1].reason == "unused_import"
    first, nested, second, repeated, _ = outcomes
    assert first.requested == second.requested == r"\_table.md"
    assert nested.ancestry == repeated.ancestry == ("_table.md",)
    assert doc.text[nested.start : nested.end] == doc.text[repeated.start : repeated.end] == body
    assert all(item.start is not None for item in outcomes[:-1])
    assert doc.text[first.start : first.end] == doc.text[second.start : second.end]
    assert first.start != second.start

    missing: list[str] = []
    assert not clean_markdown(
        r"import Table from '/snippets/\\_table.md';" + "\n<Table />",
        snippet_root=snippets,
        missing=missing,
    )
    assert missing == [r"\\_table.md"]


@pytest.mark.parametrize(
    ("target", "reason"),
    [
        ("../_outside.md", "invalid_path"),
        (r"\_alias.md", "invalid_path"),
        ("_outside.js", "unsupported_format"),
        (r"\_loop.md", "recursive_or_depth_limit"),
        (r"\_big.md", "size_limit"),
    ],
)
def test_snippet_normalization_keeps_existing_safety_limits(
    tmp_path: Path, target: str, reason: str
) -> None:
    snippets = tmp_path / ".snippets"
    snippets.mkdir()
    outside = tmp_path / "_outside.md"
    outside.write_text("Outside snippet root.")
    (snippets / "_alias.md").symlink_to(outside)
    (snippets / "_loop.md").write_text("import Loop from '/snippets/_loop.md';\n<Loop />")
    (snippets / "_big.md").write_text("x" * (4 * 1024 * 1024 + 1))
    page = tmp_path / "models.md"
    page.write_text(f"import Excerpt from '/snippets/{target}';\n<Excerpt />")
    outcomes: list[IncludeOutcome] = []
    with pytest.raises(ValueError):
        parse_file(page, tmp_path, outcomes=outcomes)
    assert outcomes[-1].reason == reason
