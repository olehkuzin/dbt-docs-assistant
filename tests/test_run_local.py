"""Offline local-launcher lifecycle checks."""

from __future__ import annotations

import json
import subprocess
from unittest.mock import Mock, patch

import httpx
from scripts.run_local import OLLAMA_URL, local_environment, main


def test_launcher_overrides_hosted_provider_settings(monkeypatch) -> None:
    monkeypatch.setenv("RAG_EMBEDDING_PROVIDER", "openrouter")
    monkeypatch.setenv("RAG_LLM_PROVIDER", "openrouter")
    env = local_environment("qwen3.8:27b")
    assert env["RAG_EMBEDDING_PROVIDER"] == env["RAG_LLM_PROVIDER"] == "ollama"
    assert env["RAG_EMBEDDING_MODEL"] == "qwen3-embedding:0.6b"
    assert env["RAG_LLM_MODEL"] == "qwen3.8:27b"
    assert env["RAG_INDEX_DIR"] == "data/index_ollama"
    assert env["RAG_API_KEY"] != env["RAG_ADMIN_API_KEY"]


def test_launcher_downloads_only_missing_models_and_runs_full_stack(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "data/corpus").mkdir(parents=True)
    downloaded = False
    commands = []

    def handle(request):
        if request.url.path == "/api/version":
            return httpx.Response(200, json={"version": "test"})
        model = json.loads(request.content)["model"]
        if model == "qwen3-embedding:0.6b":
            if not downloaded:
                return httpx.Response(404, json={"error": "missing"})
            return httpx.Response(200, json={"capabilities": ["embedding"]})
        return httpx.Response(200, json={"capabilities": ["completion"]})

    def run(command, **kwargs):
        nonlocal downloaded
        commands.append(command)
        assert kwargs["env"]["RAG_EMBEDDING_PROVIDER"] == "ollama"
        if "pull" in command:
            downloaded = True
        return subprocess.CompletedProcess(command, 0)

    client = httpx.Client(base_url=OLLAMA_URL, transport=httpx.MockTransport(handle))
    with (
        patch("scripts.run_local.shutil.which", return_value="/test/ollama"),
        patch("scripts.run_local.httpx.Client", return_value=client),
        patch("scripts.run_local.subprocess.run", side_effect=run),
        patch("scripts.run_local.subprocess.Popen") as start,
    ):
        assert main(["--api-only"]) == 0
    start.assert_not_called()
    assert commands[0] == ["/test/ollama", "pull", "qwen3-embedding:0.6b"]
    assert commands[1][-2:] == ["scripts.ingest_cli", "ingest"]
    assert commands[2][2] == "uvicorn" and commands[2][-3:] == ["127.0.0.1", "--port", "8000"]


def test_launcher_cleans_up_owned_server_when_ingestion_fails(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "data/corpus").mkdir(parents=True)
    process = Mock()
    process.poll.return_value = None
    with (
        patch("scripts.run_local.shutil.which", return_value="/test/ollama"),
        patch("scripts.run_local.ensure_server", return_value=process),
        patch("scripts.run_local.ensure_models"),
        patch(
            "scripts.run_local.subprocess.run",
            side_effect=subprocess.CalledProcessError(3, ["ingest"]),
        ) as run,
    ):
        assert main(["--api-only"]) == 1
    assert run.call_count == 1
    process.terminate.assert_called_once()
    process.wait.assert_called_once_with(timeout=5)


def test_workspace_process_failure_cleans_up_api(monkeypatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "server-only-secret")
    import pytest
    from scripts.run_local import serve_workspace

    api, ui = Mock(), Mock()
    api.poll.return_value = None
    ui.poll.return_value = 1
    ui.returncode = 1
    client = httpx.Client(
        base_url="http://127.0.0.1:8000",
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json={})),
    )
    with (
        patch("scripts.run_local.subprocess.Popen", side_effect=[api, ui]) as start,
        patch("scripts.run_local.httpx.Client", return_value=client),
        pytest.raises(RuntimeError, match="stopped unexpectedly"),
    ):
        serve_workspace(local_environment("qwen3.6:latest"))
    api.terminate.assert_called_once()
    ui.terminate.assert_not_called()
    assert any("vite.js" in arg for arg in start.call_args_list[1].args[0])
    assert start.call_args_list[1].kwargs["env"]["RAG_LOCAL_UI_ADMIN_KEY"]
    assert "OPENROUTER_API_KEY" not in start.call_args_list[1].kwargs["env"]
    assert "RAG_ADMIN_API_KEY" not in start.call_args_list[1].kwargs["env"]


def test_missing_frontend_has_a_setup_command_without_starting_models(capsys) -> None:
    with patch("scripts.run_local.Path.is_file", return_value=False):
        assert main([]) == 1
    assert "make install-ui" in capsys.readouterr().err


def test_launcher_uses_translation_mode_even_with_old_strict_env(monkeypatch):
    monkeypatch.setenv("RAG_PROMPT_VARIANT", "strict")
    assert local_environment("qwen3.6:latest")["RAG_PROMPT_VARIANT"] == "grounded"
    assert local_environment("qwen3.6:latest", "strict")["RAG_PROMPT_VARIANT"] == "strict"
