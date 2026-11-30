"""One-command local Ollama startup, model checks, ingestion and API serving."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import TextIO

import httpx

OLLAMA_URL = "http://127.0.0.1:11434"
DEMO_QUERY_KEY = "local-query-key-1234567890"
DEMO_ADMIN_KEY = "local-admin-key-1234567890"


def local_environment(chat_model: str, answer_mode: str = "grounded") -> dict[str, str]:
    env = os.environ.copy()
    env.update(
        RAG_EMBEDDING_PROVIDER="ollama",
        RAG_EMBEDDING_MODEL="qwen3-embedding:0.6b",
        RAG_EMBEDDING_DIM="1024",
        RAG_LLM_PROVIDER="ollama",
        RAG_LLM_MODEL=chat_model,
        RAG_PROMPT_VARIANT=answer_mode,
        RAG_OLLAMA_URL=OLLAMA_URL,
        RAG_INDEX_DIR="data/index_ollama",
        OLLAMA_HOST="127.0.0.1:11434",
    )
    env.setdefault("RAG_API_KEY", DEMO_QUERY_KEY)
    env.setdefault("RAG_ADMIN_API_KEY", DEMO_ADMIN_KEY)
    return env


def ensure_server(
    client: httpx.Client, executable: str, env: dict[str, str], log: TextIO
) -> subprocess.Popen[str] | None:
    try:
        client.get("/api/version").raise_for_status()
        return None
    except httpx.ConnectError:
        pass
    print("Starting local Ollama server...", flush=True)
    process = subprocess.Popen(
        [executable, "serve"], env=env, stdout=log, stderr=subprocess.STDOUT, text=True
    )
    try:
        for _ in range(60):
            if process.poll() is not None:
                log.seek(0)
                raise RuntimeError("Ollama could not start:\n" + log.read()[-1500:])
            try:
                client.get("/api/version").raise_for_status()
                return process
            except httpx.ConnectError:
                time.sleep(0.5)
        raise RuntimeError("Ollama did not become ready within 30 seconds")
    except BaseException:
        stop_server(process)
        raise


def stop_server(process: subprocess.Popen[str] | None) -> None:
    if process is not None and process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)


def ensure_models(client: httpx.Client, executable: str, env: dict[str, str]) -> None:
    for model, capability in (
        (env["RAG_EMBEDDING_MODEL"], "embedding"),
        (env["RAG_LLM_MODEL"], "completion"),
    ):
        response = client.post("/api/show", json={"model": model})
        if response.status_code == 404:
            print(f"Downloading local model {model} (first run only)...", flush=True)
            subprocess.run([executable, "pull", model], env=env, check=True)
            response = client.post("/api/show", json={"model": model})
        response.raise_for_status()
        if capability not in response.json().get("capabilities", []):
            raise RuntimeError(f"{model} does not support {capability}")


def serve_workspace(env: dict[str, str]) -> None:
    """Own the API and Vite processes; stop both when either fails or the user exits."""
    api = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"],
        env=env,
        text=True,
    )
    ui: subprocess.Popen[str] | None = None
    try:
        with httpx.Client(base_url="http://127.0.0.1:8000", timeout=1, trust_env=False) as client:
            for _ in range(60):
                if api.poll() is not None:
                    raise RuntimeError(
                        "The API could not start. Check port 8000 and its terminal log."
                    )
                try:
                    response = client.get("/health")
                    if response.status_code == 200:
                        break
                except httpx.TransportError:
                    pass
                time.sleep(0.5)
            else:
                raise RuntimeError("The API did not become ready within 30 seconds.")
        web = Path(__file__).resolve().parents[1] / "web"
        env = {
            **env,
            "RAG_LOCAL_UI_ADMIN_KEY": env.get("RAG_ADMIN_API_KEY", ""),
            "RAG_WEB_BASE": "/",
        }
        for secret in (
            "RAG_ADMIN_API_KEY",
            "MISTRAL_API_KEY",
            "COHERE_API_KEY",
            "RAG_QDRANT_API_KEY",
        ):
            env.pop(secret, None)
        # Execute Node directly so terminating this child also stops the Vite server.
        ui = subprocess.Popen(
            [
                shutil.which("node") or "node",
                str(web / "node_modules/vite/bin/vite.js"),
                "--host",
                "127.0.0.1",
                "--port",
                "8501",
                "--strictPort",
            ],
            cwd=web,
            env=env,
            text=True,
        )
        print("\nOpen the documentation tool: http://127.0.0.1:8501", flush=True)
        print("The frontend handles API authentication. Press Ctrl+C to stop.\n", flush=True)
        while api.poll() is None and ui.poll() is None:
            time.sleep(0.25)
        failed = api if api.poll() is not None else ui
        if failed.returncode:
            raise RuntimeError("A workspace process stopped unexpectedly; check its terminal log.")
    finally:
        stop_server(ui)
        stop_server(api)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chat-model", default="qwen3.6:latest")
    parser.add_argument("--answer-mode", choices=["grounded", "strict"], default="grounded")
    parser.add_argument(
        "--api-only", action="store_true", help="Serve only the API without the React frontend"
    )
    args = parser.parse_args(argv)
    frontend = Path(__file__).resolve().parents[1] / "web/node_modules/vite/bin/vite.js"
    if not args.api_only and (not frontend.is_file() or shutil.which("node") is None):
        print(
            "The frontend is not installed. Run make install-ui, then make run-local.",
            file=sys.stderr,
        )
        return 1
    executable = shutil.which("ollama")
    if executable is None:
        print("Install Ollama first: https://ollama.com/download", file=sys.stderr)
        return 1
    if not Path("data/corpus").is_dir():
        print(
            "Corpus missing. Set DBT_DOCS_REVISION to a full commit and run make corpus.",
            file=sys.stderr,
        )
        return 1
    env = local_environment(args.chat_model, args.answer_mode)
    process = None
    try:
        with (
            tempfile.TemporaryFile(mode="w+") as log,
            httpx.Client(base_url=OLLAMA_URL, timeout=2, trust_env=False) as client,
        ):
            try:
                process = ensure_server(client, executable, env, log)
                ensure_models(client, executable, env)
                print("Building/updating the local documentation index...", flush=True)
                subprocess.run(
                    [sys.executable, "-m", "scripts.ingest_cli", "ingest"], env=env, check=True
                )
                if not args.api_only:
                    serve_workspace(env)
                else:
                    print("\nOpen http://127.0.0.1:8000/docs", flush=True)
                    if env["RAG_API_KEY"] == DEMO_QUERY_KEY:
                        print(
                            "Click Authorize in /docs; paste this key only: " + DEMO_QUERY_KEY,
                            flush=True,
                        )
                    else:
                        print(
                            "In /docs, click Authorize and paste the API key only.",
                            flush=True,
                        )
                    print("Press Ctrl+C to stop.\n", flush=True)
                    subprocess.run(
                        [
                            sys.executable,
                            "-m",
                            "uvicorn",
                            "app.main:app",
                            "--host",
                            "127.0.0.1",
                            "--port",
                            "8000",
                        ],
                        env=env,
                        check=True,
                    )
            finally:
                stop_server(process)
    except KeyboardInterrupt:
        return 0
    except (OSError, RuntimeError, subprocess.CalledProcessError, httpx.HTTPError) as exc:
        print(f"Local startup failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
