"""Opt-in Qwen pair scoring in a bounded, disposable local process."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import resource
import socket
import struct
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Sequence
from importlib.metadata import version
from pathlib import Path
from typing import Any, cast

from app.ingestion.chunker import _fence_state_flags
from app.locking import remaining_seconds
from app.providers import RerankError

MODEL = "Qwen/Qwen3-Reranker-0.6B"
REVISION = "e61197ed45024b0ed8a2d74b80b4d909f1255473"
FALLBACK_MODEL = "cross-encoder/ms-marco-MiniLM-L6-v2"
FALLBACK_REVISION = "233902d25c440f23af6f7d6e94d2946bac0bee0a"
MODELS = {REVISION: MODEL, FALLBACK_REVISION: FALLBACK_MODEL}
INSTRUCTION = "Given a question about dbt, retrieve relevant documentation passages that answer it."
# Author's Apache-2.0 yes/no scoring template, with a dbt-specific instruction.
PREFIX = (
    "<|im_start|>system\nJudge whether the Document meets the requirements based on the Query "
    'and the Instruct provided. Note that the answer can only be "yes" or "no".<|im_end|>\n'
    "<|im_start|>user\n"
)
SUFFIX = "<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"
MAX_PAIRS = 40
MAX_TOKENS = 2048
DEVICE_LIMIT = 2 * 1024**3
SCORE_TIMEOUT = 2.0
_FRAME = struct.Struct("!I")
_MAX_FRAME = 2 * 1024**2
Record = dict[str, Any]


def _send(channel: socket.socket, payload: Record, until: float) -> None:
    data = json.dumps(payload, allow_nan=False, ensure_ascii=False).encode()
    if len(data) > _MAX_FRAME:
        raise RerankError("input_size")
    channel.settimeout(max(0.001, until - time.monotonic()))
    channel.sendall(_FRAME.pack(len(data)) + data)


def _receive(channel: socket.socket, until: float) -> Record:
    def read_exact(size: int) -> bytes:
        data = bytearray()
        while len(data) < size:
            time_left = until - time.monotonic()
            if time_left <= 0:
                raise TimeoutError
            channel.settimeout(time_left)
            received = channel.recv(size - len(data))
            if not received:
                raise EOFError
            data.extend(received)
        return bytes(data)

    (length,) = _FRAME.unpack(read_exact(_FRAME.size))
    if length > _MAX_FRAME:
        raise ValueError("oversized worker message")
    data = json.loads(read_exact(length))
    if not isinstance(data, dict):
        raise ValueError("invalid worker message")
    return data


class LocalReranker:
    """The supervisor owns one worker and allows one in-flight request."""

    def __init__(self, python: Path, model: Path, batch_size: int = 4) -> None:
        if batch_size not in {1, 4, 8}:
            raise ValueError("reranker batch size must be 1, 4 or 8")
        if model.name not in MODELS or not (model / "model.safetensors").is_file():
            raise ValueError("reranker requires a pinned local Qwen or MiniLM safetensors snapshot")
        self.python = python.absolute()
        self.model = model.resolve()
        self.batch_size = batch_size
        self.identity: Record = {
            "model": MODELS[model.name],
            "revision": model.name,
            "batch_size": batch_size,
            "max_tokens": MAX_TOKENS,
            "deadline_ms": int(SCORE_TIMEOUT * 1000),
            "instruction": INSTRUCTION if model.name == REVISION else None,
            "mps_allocator_limit_bytes": DEVICE_LIMIT if model.name == REVISION else None,
        }
        self.last_stats: Record = {}
        self._channel: socket.socket | None = None
        self._worker: subprocess.Popen[bytes] | None = None
        self._busy = threading.Lock()

    def start(self) -> None:
        """Load weights out of the request path and record cold startup separately."""
        with self._busy:
            if self._channel is not None:
                return
            if self._worker is not None:
                raise RerankError("worker_unavailable")
            started = time.monotonic()
            parent, child = socket.socketpair()
            try:
                self._worker = subprocess.Popen(
                    [
                        str(self.python),
                        "-m",
                        "app.reranker",
                        str(child.fileno()),
                        str(self.model),
                        str(self.batch_size),
                    ],
                    pass_fds=(child.fileno(),),
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    cwd=Path(__file__).resolve().parents[1],
                    env={
                        **os.environ,
                        "HF_HUB_OFFLINE": "1",
                        "TRANSFORMERS_OFFLINE": "1",
                        "TOKENIZERS_PARALLELISM": "false",
                        "PYTORCH_ENABLE_MPS_FALLBACK": "0",
                    },
                )
                self._channel = parent
            except OSError as exc:
                parent.close()
                raise RerankError("worker_unavailable") from exc
            finally:
                child.close()
            try:
                payload = _receive(parent, started + 120)
                if "runtime" not in payload:
                    raise RerankError(str(payload.get("error", "startup_failed")))
                self.identity.update(
                    payload["runtime"], cold_start_ms=(time.monotonic() - started) * 1000
                )
            except (OSError, EOFError, ValueError, RerankError) as exc:
                self._abort()
                if isinstance(exc, RerankError):
                    raise
                raise RerankError("startup_failed") from exc

    def rerank(self, query: str, passages: Sequence[str]) -> list[float]:
        if not self._busy.acquire(blocking=False):
            raise RerankError("busy")
        try:
            self.last_stats = {}
            if not passages:
                return []
            if len(passages) > MAX_PAIRS:
                raise RerankError("pool_limit")
            if self._channel is None:
                raise RerankError("worker_unavailable")
            until = time.monotonic() + min(SCORE_TIMEOUT, remaining_seconds())
            try:
                _send(self._channel, {"query": query, "passages": list(passages)}, until)
                payload = _receive(self._channel, until)
            except TimeoutError as exc:
                self._abort()
                raise RerankError("deadline") from exc
            except (OSError, EOFError, ValueError) as exc:
                self._abort()
                raise RerankError("worker_failed") from exc
            self.last_stats = payload.get("stats") or {}
            if "error" in payload:
                raise RerankError(str(payload["error"]))
            scores = payload.get("scores")
            if not isinstance(scores, list):
                raise RerankError("invalid_scores")
            return cast(list[float], scores)
        finally:
            self._busy.release()

    def _abort(self) -> None:
        if self._channel is not None:
            self._channel.close()
            self._channel = None
        if self._worker is not None and self._worker.poll() is None:
            self._worker.kill()

    def close(self) -> None:
        with self._busy:
            self._abort()
            if self._worker is not None:
                self._worker.wait(timeout=5)
                self._worker = None


def _fit_passage(
    encode: Callable[[str], Record], passage: str, budget: int
) -> tuple[Record, int | None]:
    pair = encode(passage)
    if len(pair["input_ids"]) <= budget:
        return pair, None
    headers = passage.split("\n", 2)
    if len(headers) != 3:
        raise RerankError("unsafe_truncation")
    title, heading, body = headers
    lead = f"{title}\n{heading}\n"
    lines = body.splitlines(keepends=True)
    flags = _fence_state_flags([line.rstrip("\r\n") for line in lines])
    offsets = []
    position = 0
    for line, in_fence in zip(lines, flags, strict=True):
        if not in_fence:
            if position and body[:position].strip():
                offsets.append(position)
            # Cut whole prose sentences when a single paragraph spans the token limit.
            # Technical examples with backticks and table rows keep their full lines.
            if "`" not in line and not line.lstrip().startswith("|"):
                offsets.extend(
                    position + match.end() for match in re.finditer(r"[.!?](?=\s)", line)
                )
        position += len(line)
    for cut in reversed(offsets):
        fitted = lead + body[:cut].rstrip()
        pair = encode(fitted)
        if len(pair["input_ids"]) <= budget:
            return pair, len(fitted)
    raise RerankError("unsafe_truncation")


def _resources(mps: bool) -> Record:
    import torch

    return {
        "worker_peak_rss_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        * (1 if sys.platform == "darwin" else 1024),
        "device_driver_bytes_sampled": torch.mps.driver_allocated_memory() if mps else None,
    }


def _worker(channel: socket.socket, model_path: Path, batch_size: int) -> None:
    import torch
    from transformers import AutoModelForCausalLM, AutoModelForSequenceClassification, AutoTokenizer

    qwen = model_path.name == REVISION
    tokenizer = AutoTokenizer.from_pretrained(
        model_path,
        padding_side="left" if qwen else "right",
        local_files_only=True,
        trust_remote_code=False,
    )
    if qwen:
        if not torch.backends.mps.is_available():
            raise RerankError("mps_unavailable")
        torch.mps.set_per_process_memory_fraction(DEVICE_LIMIT / torch.mps.recommended_max_memory())
        model = (
            AutoModelForCausalLM.from_pretrained(
                model_path,
                dtype=torch.bfloat16,
                attn_implementation="sdpa",
                local_files_only=True,
                use_safetensors=True,
                trust_remote_code=False,
            )
            .to("mps")
            .eval()
        )
        prefix = tokenizer.encode(PREFIX, add_special_tokens=False, verbose=False)
        suffix = tokenizer.encode(SUFFIX, add_special_tokens=False, verbose=False)
        label_ids = torch.tensor(tokenizer.convert_tokens_to_ids(["no", "yes"]), device="mps")
        label_weights = model.lm_head.weight.detach().index_select(0, label_ids)
    else:
        torch.set_num_threads(4)
        model = AutoModelForSequenceClassification.from_pretrained(
            model_path,
            attn_implementation="sdpa",
            local_files_only=True,
            use_safetensors=True,
            trust_remote_code=False,
        ).eval()
    cap = min(MAX_TOKENS, model.config.max_position_embeddings)

    def score(
        query: str, passages: Sequence[str], lengths: list[int], truncated: dict[int, int]
    ) -> Record:
        def encode(passage: str) -> Record:
            if qwen:
                prompt = f"<Instruct>: {INSTRUCTION}\n<Query>: {query}\n<Document>: {passage}"
                tokens = tokenizer.encode(prompt, add_special_tokens=False, verbose=False)
                return {"input_ids": prefix + tokens + suffix}
            return dict(tokenizer(query, passage, truncation=False, verbose=False))

        inputs = []
        for i, passage in enumerate(passages):
            encoded, retained = _fit_passage(encode, passage, cap)
            inputs.append(encoded)
            lengths.append(len(encoded["input_ids"]))
            if retained is not None:
                truncated[i] = retained
        scores: list[float] = []
        device_samples: list[int] = []
        with torch.inference_mode():
            for offset in range(0, len(inputs), batch_size):
                padded = tokenizer.pad(
                    inputs[offset : offset + batch_size], padding=True, return_tensors="pt"
                ).to(model.device)
                if qwen:
                    hidden = model.model(**padded, use_cache=False).last_hidden_state[:, -1, :]
                    logits = torch.nn.functional.linear(hidden, label_weights).float()
                    scores.extend(logits.softmax(dim=-1)[:, 1].tolist())
                    device_samples.append(torch.mps.driver_allocated_memory())
                else:
                    scores.extend(model(**padded).logits[:, 0].tolist())
        if not all(math.isfinite(value) for value in scores):
            raise RerankError("invalid_scores")
        return {"scores": scores, "device_samples": device_samples}

    warm_start = time.monotonic()
    warm = score(
        "What is the capital of China?",
        ["The capital of China is Beijing.", "Gravity attracts objects."],
        [],
        {},
    )
    if len(warm["scores"]) != 2 or not warm["scores"][0] > warm["scores"][1]:
        raise RerankError("smoke_ranking_failed")
    hashes = {}
    for name in ("model.safetensors", "tokenizer.json", "tokenizer_config.json", "config.json"):
        with (model_path / name).open("rb") as artifact:
            hashes[name] = hashlib.file_digest(artifact, "sha256").hexdigest()
    _send(
        channel,
        {
            "runtime": {
                "device": model.device.type,
                "dtype": str(model.dtype),
                "attention": "sdpa",
                "cpu_threads": torch.get_num_threads() if not qwen else None,
                "max_tokens": cap,
                "artifact_sha256": hashes,
                "python": sys.version.split()[0],
                "packages": {
                    name: version(name)
                    for name in (
                        "torch",
                        "transformers",
                        "tokenizers",
                        "safetensors",
                        "huggingface-hub",
                        "numpy",
                    )
                },
                "startup_resources": _resources(qwen),
                "smoke_scores": warm["scores"],
                "warmup_and_hash_ms": (time.monotonic() - warm_start) * 1000,
            }
        },
        time.monotonic() + 10,
    )
    while True:
        request = _receive(channel, time.monotonic() + 3600)
        lengths: list[int] = []
        truncated: dict[int, int] = {}
        try:
            reply = score(request["query"], request["passages"], lengths, truncated)
        except RerankError as exc:
            reply = {"error": str(exc)}
        except ValueError:
            reply = {"error": "scoring_failed"}
        except RuntimeError as exc:
            reply = {
                "error": "device_memory"
                if "out of memory" in str(exc).casefold()
                else "scoring_failed"
            }
        device_samples = reply.pop("device_samples", [])
        resources = _resources(qwen)
        if qwen:
            resources["device_driver_bytes_sampled"] = max(
                [resources["device_driver_bytes_sampled"], *device_samples]
            )
        reply["stats"] = {
            **resources,
            "pair_tokens": lengths,
            "truncated_pairs": list(truncated),
            "retained_characters": truncated,
        }
        if reply.get("error") == "unsafe_truncation":
            reply["stats"]["failed_pair"] = len(lengths)
        _send(channel, reply, time.monotonic() + 5)


def _main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fd", type=int)
    parser.add_argument("model", type=Path)
    parser.add_argument("batch", type=int)
    args = parser.parse_args()
    with socket.socket(fileno=args.fd) as channel:
        try:
            _worker(channel, args.model, args.batch)
        except (OSError, EOFError):
            return
        except (ImportError, RerankError, ValueError, RuntimeError) as exc:
            error = str(exc) if isinstance(exc, RerankError) else "runtime_incompatible"
            _send(channel, {"error": error}, time.monotonic() + 5)


if __name__ == "__main__":
    _main()
