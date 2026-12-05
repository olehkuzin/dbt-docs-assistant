"""Deterministic tests for local scorer bounds without loading weights."""

import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
from app.providers import RerankError
from app.reranker import REVISION, LocalReranker, _fit_passage


def test_over_limit_pair_retains_metadata_and_complete_code() -> None:
    def encode(passage):
        return {"input_ids": list("Query\n" + passage)}

    preserved = "Title\nFirst > Second\nIntro.\n\n```sql\nselect 1\n```"
    passage = preserved + "\n\nContinuing prose. " + "Trailing words " * 20
    fit, retained = _fit_passage(encode, passage, 57)
    assert retained == len(preserved)
    assert "".join(fit["input_ids"]) == "Query\n" + preserved
    with pytest.raises(RerankError, match="unsafe_truncation"):
        _fit_passage(encode, "Title\nHeading\n```sql\n" + "x" * 80 + "\n```", 40)


def test_scoring_deadline_kills_and_reaps_worker(monkeypatch, tmp_path: Path) -> None:
    model = tmp_path / REVISION
    model.mkdir()
    (model / "model.safetensors").touch()
    scorer = LocalReranker(Path(sys.executable), model)
    worker = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(20)"])
    channel, peer = socket.socketpair()
    monkeypatch.setattr(scorer, "_worker", worker)
    monkeypatch.setattr(scorer, "_channel", channel)
    monkeypatch.setattr("app.reranker.remaining_seconds", lambda: 0.025)
    try:
        started = time.monotonic()
        with pytest.raises(RerankError, match="deadline"):
            scorer.rerank("query", ["passage"])
        assert time.monotonic() - started < 1
        with pytest.raises(RerankError, match="worker_unavailable"):
            scorer.rerank("query", ["passage"])
    finally:
        peer.close()
        scorer.close()
    assert worker.returncode is not None and worker.returncode < 0
