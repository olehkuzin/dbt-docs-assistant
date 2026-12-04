import json
from pathlib import Path

import pytest
from app.models import Chunk
from eval.benchmark import EvidenceResolver, audit_splits, load_cases, paired_interval, rank_metrics
from eval.compare import apply_reviews, comparison, export_review, markdown
from eval.metrics import outcome, summarize

REVISION = "a" * 40


def span(name: str, path: str, quote: str, claim: str = "first") -> dict:
    return {"id": name, "path": path, "quote": quote, "revision": REVISION, "claim_ids": [claim]}


def case() -> dict:
    return {
        "schema_version": 1,
        "id": "benchmark-a",
        "group_id": "cluster-a",
        "split": "dev",
        "question": "How are models and tests configured?",
        "tags": ["technical"],
        "language": "en",
        "answerability": "answerable",
        "required_claims": [{"id": "first", "text": "SQL statements transform data."}],
        "evidence": [span("primary", "models.md", "Models transform warehouse data")],
        "evidence_sets": [["primary"]],
        "label_review": {"status": "draft", "author": "label-author"},
    }


def write_cases(path: Path, *rows: dict) -> Path:
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))
    return path


def test_evidence_alternatives_and_joint_spans_use_unique_relevance() -> None:
    primary = {"ids": ["a", "a-copy"], "relevance": 3}
    second = {"ids": ["b"], "relevance": 2}
    alternative = {"ids": ["c"], "relevance": 3}
    alternatives = [[primary, second], [alternative]]
    partial = rank_metrics(alternatives, ["x", "a", "a-copy"])
    assert (partial["recall"], partial["complete"], partial["mrr"]) == (0.5, 0, 0.5)
    assert 0 < partial["ndcg"] < 1
    assert rank_metrics(alternatives, ["a", "b"])["complete"] == 1
    assert rank_metrics(alternatives, ["c"])["complete"] == 1
    assert rank_metrics([[{"ids": ["c"]}]], ["c"])["ndcg"] is None


def test_review_and_split_guards(tmp_path) -> None:
    first = case()
    path = write_cases(tmp_path / "dev.jsonl", first)
    with pytest.raises(ValueError, match="not been independently approved"):
        load_cases(path, require_reviewed=True)
    first["label_review"].update(status="approved", reviewer="LABEL-AUTHOR")
    with pytest.raises(ValueError, match="independent of the author"):
        load_cases(write_cases(path, first), require_reviewed=True)
    first["label_review"]["reviewer"] = "subject-reviewer"
    assert load_cases(write_cases(path, first), require_reviewed=True)
    second = {**first, "id": "benchmark-b", "split": "test", "question": "Another phrasing"}
    test_path = write_cases(tmp_path / "test.jsonl", second)
    with pytest.raises(ValueError, match=r"group .* crosses"):
        audit_splits([path, test_path], [])
    second["group_id"] = "cluster-b"
    write_cases(test_path, second)
    with pytest.raises(ValueError, match="overlaps dev and test"):
        audit_splits([path, test_path], [])
    with pytest.raises(ValueError, match="overlaps legacy and test"):
        audit_splits([test_path], [path])


def test_versioned_source_resolution_uses_offsets_and_detects_missing_source(tmp_path) -> None:
    (tmp_path / ".source.json").write_text(json.dumps({"revision": REVISION}))
    text = "## First\n\nOne fact here.\n\n## Second\n\nOne fact here."
    (tmp_path / "example.md").write_text(text)
    start = text.index("One")
    source = span("span", "example.md", "One fact here.")
    old = Chunk("old", "One fact here.", "doc", "example.md", "Example", "First")
    good = Chunk(
        "good",
        "One fact here.",
        "doc",
        "example.md",
        "Example",
        "First",
        char_start=start,
        char_end=start + len("One fact here."),
    )
    resolver = EvidenceResolver(tmp_path, [good, old])
    assert resolver.resolve(source)["resolution"] == "ambiguous_span"
    found = resolver.resolve({**source, "heading": ["First"]})
    assert found["source_text"] == "One fact here."
    assert found["resolved_start"] == start
    assert found["ids"] == ["good"]
    assert resolver.resolve({**source, "revision": "b" * 40})["resolution"] == "revision_mismatch"
    assert resolver.resolve({**source, "path": "missing.md"})["resolution"] == "source_missing"
    with pytest.raises(ValueError, match="outside corpus"):
        resolver.resolve({**source, "path": "../example.md"})


def test_typed_review_workflow_and_error_denominators(service, tmp_path) -> None:
    service.ingest()
    regular = case()
    private = {
        **case(),
        "id": "private",
        "group_id": "private",
        "question": "What is my private account identifier?",
        "answerability": "unanswerable",
        "unanswerable_reason": "Private account.",
        "evidence": [],
        "evidence_sets": [],
        "required_claims": [],
    }
    # The fixture has no pinned revision. This remains an answerable case with a corpus gap.
    report = comparison(service, write_cases(tmp_path / "cases.jsonl", regular, private))
    assert report["questions"][0]["arms"]["hybrid"]["evidence"][0]["parsed"] is False
    trial = report["questions"][0]["arms"]["hybrid"]
    assert trial["evidence"][0]["resolution"] == "revision_mismatch"
    trial.update(
        status="answered",
        answer="SQL statements transform data.",
        citations=[
            {"ref": "c1", "path": "models.md", "text": "SQL statements transform data."},
        ],
    )
    report["questions"][1]["arms"]["hybrid"].update(status="error")
    destination = tmp_path / "blind.json"
    export_review(report, destination)
    packet = json.loads(destination.read_text())
    key = json.loads(destination.with_suffix(".key.json").read_text())
    token = next(
        token
        for token, target in key["mapping"].items()
        if target == {"question": regular["id"], "arm": "hybrid"}
    )
    assert all("arm" not in entry for entry in packet["entries"])
    assessment = {
        "schema_version": 1,
        "reviewer": "subject-reviewer",
        "correct": True,
        "required_claims_met": ["first"],
        "claims": [
            {
                "text": "SQL statements transform data.",
                "verdict": "supported",
                "supporting_refs": ["c1"],
            },
        ],
    }
    apply_reviews(report, {"entries": [{"key": token, "review": assessment}]}, key)
    assert outcome(trial, True, report["questions"][0]) == "Supported"
    hybrid = summarize(report)["overall"]["hybrid"]
    assert hybrid["answer"]["supported_answers"]["value"] == 1
    assert hybrid["answer"]["citation_precision"]["value"] == 1
    assert hybrid["answer"]["abstention_recall"]["value"] == 0
    assert hybrid["answer"]["execution_failure"]["value"] == 0.5
    assert hybrid["questions_without_complete_indexed_set"] == 1
    assert "Reviewed answer metrics" in markdown(report)


def test_group_bootstrap_refuses_tiny_samples_and_is_deterministic() -> None:
    assert paired_interval({"one": [1.0, -1.0]}) is None
    groups = {f"group-{number}": [1.0, 1.0] for number in range(8)}
    assert paired_interval(groups) == [1, 1]
