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
