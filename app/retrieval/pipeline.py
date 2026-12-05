"""Retrieval pipeline: vector -> (bm25 -> RRF) -> rerank.

Stage toggles exist purely so the eval harness can measure each variant
independently (baseline / +hybrid / +rerank).
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from dataclasses import replace as dc_replace

from app.config import Settings
from app.models import ScoredChunk, embedding_text
from app.providers import Embedder, Reranker, RerankError
from app.retrieval.hybrid import BM25Index, reciprocal_rank_fusion
from app.retrieval.store import VectorStore


@dataclass(frozen=True, slots=True)
class RankedPassage:
    id: str
    score: float


@dataclass(slots=True)
class RetrievalDiagnostics:
    order: dict[str, list[RankedPassage]] = field(default_factory=dict)
    latency_ms: dict[str, float] = field(default_factory=dict)
    embedding_calls: int = 0
    rerank_calls: int = 0
    fallback: str | None = None

    def observe(self, stage: str, chunks: list[ScoredChunk], enabled: bool) -> None:
        if enabled:
            self.order[stage] = [RankedPassage(item.chunk_id, item.score) for item in chunks]


@dataclass(slots=True)
class RetrievalResult:
    chunks: list[ScoredChunk]
    stages: dict[str, int] = field(default_factory=dict)
    latency_ms: float = 0.0
    candidate_ids: tuple[str, ...] = ()
    diagnostics: RetrievalDiagnostics = field(default_factory=RetrievalDiagnostics)


@dataclass(slots=True)
class RetrievalConfig:
    """Per-call overrides of the global feature flags (used by eval variants)."""

    enable_hybrid: bool = True
    enable_rerank: bool = True
    top_k: int = 5
    vector_candidates: int = 20
    bm25_candidates: int = 20
    rerank_candidates: int = 20

    bm25_only: bool = False

    @classmethod
    def from_settings(cls, settings: Settings, top_k: int | None = None) -> RetrievalConfig:
        return cls(
            enable_hybrid=settings.enable_hybrid,
            enable_rerank=settings.enable_rerank,
            top_k=top_k or settings.default_top_k,
            vector_candidates=settings.vector_candidates,
            bm25_candidates=settings.bm25_candidates,
            rerank_candidates=settings.rerank_candidates,
        )


class Retriever:
    def __init__(
        self,
        store: VectorStore,
        embedder: Embedder,
        settings: Settings,
        bm25: BM25Index | None = None,
        reranker: Reranker | None = None,
    ) -> None:
        self.store = store
        self.embedder = embedder
        self.settings = settings
        self.bm25 = bm25 if bm25 is not None else BM25Index()
        self.reranker = reranker

    def rebuild_bm25(self) -> int:
        chunks = self.store.all_chunks()
        self.bm25.build(chunks)
        return len(self.bm25)

    def retrieve(
        self,
        query: str,
        config: RetrievalConfig | None = None,
        doc_ids: list[str] | None = None,
        *,
        capture_order: bool = False,
        experimental_scorer: Reranker | None = None,
    ) -> RetrievalResult:
        cfg = config or RetrievalConfig.from_settings(self.settings)
        started = time.perf_counter()
        diagnostics = RetrievalDiagnostics()
        stages = {}
        if cfg.bm25_only:
            stage_started = time.perf_counter()
            candidates = self.bm25.search(query, cfg.bm25_candidates, doc_ids=doc_ids)
            diagnostics.latency_ms["bm25"] = (time.perf_counter() - stage_started) * 1000
            diagnostics.observe("bm25", candidates, capture_order)
            stages["bm25"] = len(candidates)
        else:
            stage_started = time.perf_counter()
            query_vec = self.embedder.embed_query(query)
            diagnostics.embedding_calls = 1
            diagnostics.latency_ms["embedding"] = (time.perf_counter() - stage_started) * 1000
            stage_started = time.perf_counter()
            candidates = self.store.search(query_vec, cfg.vector_candidates, doc_ids=doc_ids)
            diagnostics.latency_ms["dense"] = (time.perf_counter() - stage_started) * 1000
            diagnostics.observe("dense", candidates, capture_order)
            stages["vector"] = len(candidates)
            if cfg.enable_hybrid:
                stage_started = time.perf_counter()
                bm25_hits = self.bm25.search(query, cfg.bm25_candidates, doc_ids=doc_ids)
                diagnostics.latency_ms["bm25"] = (time.perf_counter() - stage_started) * 1000
                diagnostics.observe("bm25", bm25_hits, capture_order)
                stages["bm25"] = len(bm25_hits)
                stage_started = time.perf_counter()
                candidates = reciprocal_rank_fusion([candidates, bm25_hits], k=self.settings.rrf_k)
                diagnostics.latency_ms["fusion"] = (time.perf_counter() - stage_started) * 1000
        candidate_ids = tuple(item.chunk_id for item in candidates)
        diagnostics.observe("candidates", candidates, capture_order)
        stages["after_fusion"] = len(candidates)

        scorer = experimental_scorer if experimental_scorer is not None else self.reranker
        if cfg.enable_rerank and scorer is not None and candidates:
            pool = candidates[: cfg.rerank_candidates]
            diagnostics.observe("rerank_input", pool, capture_order)
            diagnostics.rerank_calls = 1
            stage_started = time.perf_counter()
            try:
                scores = scorer.rerank(query, [embedding_text(c.chunk) for c in pool])
                if experimental_scorer is not None and (
                    not isinstance(scores, list)
                    or len(scores) != len(pool)
                    or any(
                        type(score) not in {float, int} or not -math.inf < score < math.inf
                        for score in scores
                    )
                ):
                    raise RerankError("invalid_scores")
                candidates = sorted(
                    (
                        dc_replace(item, rerank_score=score, score=score)
                        for item, score in zip(pool, scores, strict=True)
                    ),
                    key=lambda item: item.score,
                    reverse=True,
                )
                stages["reranked"] = len(pool)
            except (RerankError, TimeoutError) as exc:
                if experimental_scorer is None:
                    raise
                diagnostics.fallback = "deadline" if isinstance(exc, TimeoutError) else str(exc)
            finally:
                diagnostics.latency_ms["rerank"] = (time.perf_counter() - stage_started) * 1000

        final = candidates[: cfg.top_k]
        for rank, item in enumerate(final, start=1):
            item.rank = rank
        diagnostics.observe("ranked", final, capture_order)

        return RetrievalResult(
            chunks=final,
            stages=stages,
            candidate_ids=candidate_ids,
            latency_ms=(time.perf_counter() - started) * 1000,
            diagnostics=diagnostics,
        )
