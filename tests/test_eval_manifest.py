import copy
import json

import pytest
from app.service import Service
from eval.benchmark import load_cases
from eval.compare import comparison_configs
from eval.manifest import archive_embedding_pin, run_manifest, runtime_metadata, verify_replay
from eval.run_eval import EVAL_DIR, eval_settings


def test_manifest_rejects_configuration_and_archive_drift(tmp_path, monkeypatch) -> None:
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    for path in (EVAL_DIR / "smoke_corpus").glob("*.md"):
        (corpus / path.name).write_bytes(path.read_bytes())
    (corpus / ".source.json").write_text(json.dumps({"revision": "a" * 40}))
    settings = eval_settings(corpus, "fake", "hash").model_copy(
        update={"index_dir": tmp_path / "index", "api_key": "do-not-serialize-credential"}
    )
    service = Service(settings)
    monkeypatch.setenv("PYTHONHASHSEED", "0")
    monkeypatch.setattr("eval.manifest._code_state", lambda: {"commit": "abc", "dirty": False})
    try:
        service.ingest()
        dataset = EVAL_DIR / "smoke_dataset.jsonl"
        serving, configs = comparison_configs(settings)
        manifest = run_manifest(
            service,
            dataset,
            load_cases(dataset),
            ["eval.compare", "--offline"],
            serving,
            configs,
            runtime=runtime_metadata(settings),
            archive_embedding_digest=None,
        )
        verify_replay(manifest, manifest)
        assert "do-not-serialize-credential" not in json.dumps(manifest)
        for key in ("index_sha256", "rubric_sha256", "prompt_code_sha256"):
            drift = copy.deepcopy(manifest)
            drift["identity"][key] = "changed"
            with pytest.raises(ValueError, match=key):
                verify_replay(manifest, drift)
        drift = copy.deepcopy(manifest)
        drift["identity"]["settings"]["max_context_tokens"] += 1
        with pytest.raises(ValueError, match="settings"):
            verify_replay(manifest, drift)
        drift["code"]["dirty"] = True
        with pytest.raises(ValueError, match="clean Git revision"):
            verify_replay(manifest, drift)
    finally:
        service.close()


def test_legacy_ollama_archive_cannot_claim_bound_identity(service, tmp_path) -> None:
    settings = service.settings.model_copy(
        update={"index_dir": tmp_path, "embedding_provider": "ollama", "embedding_model": "local"}
    )
    archive = tmp_path / "index.npz"
    archive.write_bytes(b"index")
    runtime = {"models": {"local": {"digest": "a" * 64}}}
    assert archive_embedding_pin(settings, runtime) is None
    assert archive_embedding_pin(settings, runtime, fresh=True) == "a" * 64
    changed = {"models": {"local": {"digest": "b" * 64}}}
    with pytest.raises(ValueError, match="embedding model changed"):
        archive_embedding_pin(settings, changed)
    archive.write_bytes(b"replacement")
    assert archive_embedding_pin(settings, runtime) is None
