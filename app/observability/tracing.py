"""Tracing / observability.

A single `Tracer` writes one structured record per request (query, retrieved
chunks and scores, prompt variant, latency, token usage, cost). Backed by an
in-memory ring buffer and a JSONL file; Langfuse can be plugged in behind the
same interface without touching call sites.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from collections import deque
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Any

from app.locking import BusyError, process_lock

# approximate USD per 1M tokens; override as models change
PRICING = {
    # USD per 1M tokens; approximate Mistral public list prices. Override as needed.
    "mistral-large-latest": {"input": 2.0, "output": 6.0},
    "mistral-medium-latest": {"input": 0.4, "output": 2.0},
    "mistral-small-latest": {"input": 0.1, "output": 0.3},
    "open-mistral-nemo": {"input": 0.15, "output": 0.15},
}


def estimate_cost(model: str, input_tokens: int, output_tokens: int) -> float | None:
    """Estimated USD cost, or None when the model has no known pricing.

    Returning None (rather than 0.0) keeps "unknown/offline" distinguishable from
    "genuinely free" in traces and eval reports.
    """
    price = PRICING.get(model)
    if not price:
        return None
    return (input_tokens / 1_000_000) * price["input"] + (output_tokens / 1_000_000) * price[
        "output"
    ]


@dataclass(slots=True)
class TraceRecord:
    trace_id: str
    question: str
    answer: str
    found: bool
    prompt_variant: str
    retrieved: list[dict[str, Any]] = field(default_factory=list)
    stage_counts: dict[str, int] = field(default_factory=dict)
    citations: list[str] = field(default_factory=list)
    latency_ms: float = 0.0
    retrieval_latency_ms: float = 0.0
    generation_latency_ms: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float | None = None
    model: str = ""
    answer_status: str = ""
    error: str | None = None
    timestamp: float = field(default_factory=time.time)
    cost_scope: str = "successful_llm_completion_only_excludes_embeddings_retries_and_failures"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class Tracer:
    def __init__(
        self,
        log_path: Path | None = None,
        max_memory: int = 500,
        max_bytes: int = 5_000_000,
        backups: int = 3,
        include_content: bool = False,
    ) -> None:
        self.log_path = Path(log_path) if log_path else None
        self._recent: deque[TraceRecord] = deque(maxlen=max_memory)
        self._lock = threading.Lock()
        self.max_bytes = max_bytes
        self.backups = backups
        self.include_content = include_content
        self.dropped_logs = 0

    def record(self, trace: TraceRecord) -> None:
        if not self.include_content:
            trace = replace(trace, question="[redacted]", answer="[redacted]")
        with self._lock:
            self._recent.append(trace)
            if not self.log_path:
                return
            try:
                self.log_path.parent.mkdir(parents=True, exist_ok=True)
                with process_lock(self.log_path.with_suffix(".lock")):
                    encoded = json.dumps(trace.to_dict(), ensure_ascii=False) + "\n"
                    if len(encoded.encode()) > self.max_bytes:
                        raise ValueError("trace exceeds log budget")
                    if (
                        self.log_path.exists()
                        and self.log_path.stat().st_size + len(encoded.encode()) > self.max_bytes
                    ):
                        for n in range(self.backups, 0, -1):
                            source = (
                                self.log_path
                                if n == 1
                                else self.log_path.with_suffix(f".jsonl.{n - 1}")
                            )
                            if source.exists():
                                source.replace(self.log_path.with_suffix(f".jsonl.{n}"))
                    with self.log_path.open("a", encoding="utf-8") as fh:
                        fh.write(encoded)
            except (OSError, ValueError, BusyError):
                self.dropped_logs += 1
                logging.getLogger(__name__).warning("trace persistence unavailable")

    def recent(self, limit: int = 50) -> list[TraceRecord]:
        if limit < 0:
            raise ValueError("trace limit must be nonnegative")
        if limit == 0:
            return []
        with self._lock:
            items = list(self._recent)
        return items[-min(limit, 500) :][::-1]

    def stats(self) -> dict[str, Any]:
        with self._lock:
            items = list(self._recent)
        if not items:
            return {"count": 0}
        latencies = sorted(i.latency_ms for i in items)
        return {
            "count": len(items),
            "abstain_rate": round(
                sum(1 for i in items if not i.found and not i.error) / len(items), 3
            ),
            "dropped_logs": self.dropped_logs,
            "p50_latency_ms": round(_pct(latencies, 50), 1),
            "p95_latency_ms": round(_pct(latencies, 95), 1),
            "avg_cost_usd": _avg_cost(items),
            "errors": sum(1 for i in items if i.error),
        }


def _avg_cost(items: list[TraceRecord]) -> float | None:
    known = [i.cost_usd for i in items if i.cost_usd is not None]
    return round(sum(known) / len(known), 6) if known else None


def _pct(sorted_values: list[float], pct: int) -> float:
    if not sorted_values:
        return 0.0
    idx = min(len(sorted_values) - 1, round((pct / 100) * (len(sorted_values) - 1)))
    return sorted_values[idx]
