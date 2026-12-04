"""Capture and verify the identity of a passage-level comparison run."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import subprocess
from dataclasses import asdict
from importlib.metadata import version
from pathlib import Path

import httpx
from app.config import Settings
from app.generation import generator
from app.retrieval.pipeline import RetrievalConfig
from app.retrieval.store import LocalVectorStore
from app.service import Service

from eval.benchmark import Record, corpus_revision, rubric_digest
from eval.run_eval import corpus_digest, settings_summary


def file_sha256(path: Path) -> str | None:
    if not path.is_file():
        return None
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _code_state() -> Record:
    root = Path(__file__).resolve().parents[1]
    if not (root / ".git").exists():
        return {"commit": None, "dirty": None}
    try:
        commit = subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=root,
            text=True,
            timeout=5,
            stderr=subprocess.DEVNULL,
        ).strip()
        dirty = bool(
            subprocess.check_output(
                ["git", "status", "--porcelain"],
                cwd=root,
                text=True,
                timeout=5,
                stderr=subprocess.DEVNULL,
            ).strip()
        )
    except (OSError, subprocess.SubprocessError):
        return {"commit": None, "dirty": None}
    return {"commit": commit, "dirty": dirty}


def runtime_metadata(settings: Settings) -> Record:
    """Collect local runtime identity without issuing an inference request."""
    runtime: Record = {"version": None, "models": {}, "warm_models_before": None}
    if settings.llm_provider != "ollama":
        runtime["models"] = {"embedding": "built-in hash", "chat": "built-in extractive stub"}
        return runtime
    needed = {settings.embedding_model, settings.llm_model}
    with httpx.Client(base_url=settings.ollama_url, trust_env=False, timeout=3) as client:
        for path, key in (
            ("/api/version", "version"),
            ("/api/tags", "models"),
            ("/api/ps", "warm_models_before"),
        ):
            try:
                response = client.get(path)
                response.raise_for_status()
                result = response.json()
                if key == "version":
                    runtime[key] = result["version"]
                elif key == "warm_models_before":
                    runtime[key] = sorted(
                        model["name"] for model in result["models"] if model["name"] in needed
                    )
                else:
                    for model in result["models"]:
                        if model["name"] in needed:
                            digest = model.get("digest")
                            runtime["models"][model["name"]] = {
                                "digest": digest
                                if isinstance(digest, str) and re.fullmatch(r"[a-f0-9]{64}", digest)
                                else None,
                                "quantization": model.get("details", {}).get("quantization_level"),
                                "size_bytes": model.get("size"),
                                "template_sha256": None,
                                "tokenizer_type": None,
                                "model_parameters_sha256": None,
                            }
            except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
                continue
        for name, metadata in runtime["models"].items():
            try:
                response = client.post("/api/show", json={"model": name})
                response.raise_for_status()
                info = response.json()
                for key in ("template", "parameters"):
                    if isinstance(info.get(key), str):
                        field = (
                            "template_sha256" if key == "template" else "model_parameters_sha256"
                        )
                        metadata[field] = hashlib.sha256(info[key].encode()).hexdigest()
                metadata["tokenizer_type"] = info.get("model_info", {}).get("tokenizer.ggml.model")
            except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
                continue
    return runtime


def model_digest(runtime: Record, name: str) -> str | None:
    digest = runtime["models"].get(name, {}).get("digest")
    return digest if isinstance(digest, str) else None


def archive_embedding_pin(
    settings: Settings, runtime: Record, *, fresh: bool = False
) -> str | None:
    """Bind a newly built Ollama archive to its resolved embedding digest."""
    if settings.embedding_provider != "ollama":
        return None
    archive = settings.index_dir / "index.npz"
    pin = settings.index_dir / "comparison-embedding.json"
    digest = model_digest(runtime, settings.embedding_model)
    checksum = file_sha256(archive)
    if fresh and digest and checksum:
        staged = pin.with_suffix(".tmp")
        staged.write_text(
            json.dumps({"archive_sha256": checksum, "embedding_digest": digest}) + "\n"
        )
        staged.replace(pin)
        return digest
    if pin.is_file():
        saved = json.loads(pin.read_text())
        if saved.get("archive_sha256") == checksum:
            if digest and saved.get("embedding_digest") != digest:
                raise ValueError(
                    "embedding model changed for the cached archive; use a new workdir"
                )
            return digest
    return None


def run_manifest(
    service: Service,
    dataset: Path,
    cases: list[Record],
    command: list[str],
    serving: str,
    configs: dict[str, RetrievalConfig],
    *,
    runtime: Record,
    archive_embedding_digest: str | None,
) -> Record:
    settings = service.settings
    store = service.retriever.store
    if not isinstance(store, LocalVectorStore):
        raise ValueError("comparison requires an isolated transactional archive")
    prompt_file = Path(generator.__file__)
    return {
        "schema_version": 1,
        "code": _code_state(),
        "command": command,
        "identity": {
            "corpus_revision": corpus_revision(settings.corpus_dir),
            "corpus_sha256": corpus_digest(settings.corpus_dir),
            "dataset_sha256": file_sha256(dataset),
            "rubric_sha256": rubric_digest(cases),
            "index_sha256": file_sha256(settings.index_dir / "index.npz"),
            "index_embedding_digest": archive_embedding_digest,
            "index_fingerprint": store.fingerprint or None,
            "configured_fingerprint": settings.ingestion_fingerprint(),
            "generation": store.generation or None,
            "prompt_code_sha256": file_sha256(prompt_file),
            "prompt_variant": settings.prompt_variant,
            "settings": {
                **settings_summary(settings),
                "chunk_hard_max_chars": settings.chunk_hard_max_chars,
                "max_document_bytes": settings.max_document_bytes,
                "chunk_strategy": settings.chunk_strategy,
                "vector_store": settings.vector_store,
                "rrf_k": settings.rrf_k,
                "request_timeout_seconds": settings.request_timeout_seconds,
            },
            "retrieval_arms": {name: asdict(cfg) for name, cfg in configs.items()},
            "order": {"strategy": "round_robin", "initial": list(configs), "serving": serving},
            "decoding": {"temperature": 0, "seed": None, "think": False}
            if settings.llm_provider == "ollama"
            else {"strategy": "deterministic"},
            "runtime": {
                key: value for key, value in runtime.items() if key != "warm_models_before"
            },
            "environment": {
                "os": platform.platform(),
                "machine": platform.machine(),
                "processor": platform.processor() or None,
                "cpu_count": os.cpu_count(),
                "python": platform.python_version(),
                "python_hash_seed": os.environ.get("PYTHONHASHSEED"),
                "dependencies": {
                    package: version(package) for package in ("httpx", "numpy", "pydantic")
                },
            },
        },
        "timing": {
            "warm_models_before": runtime["warm_models_before"],
            "scope": "in-process; excludes ingestion, HTTP API and human review",
        },
        "split_counts": {
            name: sum(case.get("split", "legacy") == name for case in cases)
            for name in sorted({case.get("split", "legacy") for case in cases})
        },
    }


def verify_replay(expected: Record, current: Record) -> None:
    if expected.get("schema_version") != 1:
        raise ValueError("replay requires a version 1 run manifest")
    code = current["code"]
    if not code["commit"] or code["dirty"] is not False or expected.get("code") != code:
        raise ValueError("replay requires the same clean Git revision")
    identity = current["identity"]
    if (
        any(
            not identity[field]
            for field in (
                "corpus_revision",
                "index_sha256",
                "index_fingerprint",
                "generation",
            )
        )
        or identity["index_fingerprint"] != identity["configured_fingerprint"]
    ):
        raise ValueError("replay requires a pinned corpus and matching prebuilt archive")
    if not re.fullmatch(r"[a-f0-9]{40}", identity["corpus_revision"]):
        raise ValueError("replay requires a full corpus commit SHA")
    seed = identity["environment"]["python_hash_seed"]
    if not seed or not seed.isascii() or not seed.isdecimal():
        raise ValueError("replay requires a numeric PYTHONHASHSEED in both runs")
    settings = identity["settings"]
    if settings["llm_provider"] == "ollama":
        runtime = identity["runtime"]
        if not runtime["version"] or any(
            not runtime["models"].get(settings[key], {}).get("digest")
            or not runtime["models"][settings[key]].get("template_sha256")
            for key in ("embedding_model", "llm_model")
        ):
            raise ValueError("replay requires resolved Ollama models and template identities")
        if identity["index_embedding_digest"] != model_digest(runtime, settings["embedding_model"]):
            raise ValueError("replay requires an archive bound to its resolved embedding digest")
    previous = expected.get("identity", {})
    differences = sorted(
        key for key in identity.keys() | previous.keys() if identity.get(key) != previous.get(key)
    )
    if differences:
        raise ValueError("replay identity mismatch: " + ", ".join(differences))
