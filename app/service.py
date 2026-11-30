"""Service container: builds and holds the wired pipeline for the API and eval."""

from __future__ import annotations

import json
import os
import threading
import time
import uuid
from contextlib import ExitStack, suppress

from app.config import Settings, get_settings, load_env_file
from app.generation.generator import GenerationResult, Generator
from app.ingestion.indexer import Ingestor, IngestStats
from app.locking import BusyError, deadline, process_lock, remaining_seconds
from app.observability.tracing import Tracer, TraceRecord, estimate_cost
from app.providers import (
    Embedder,
    LexicalReranker,
    LLMClient,
    ProviderError,
    Reranker,
    build_embedder,
    build_llm,
    check_ollama_model,
)
from app.retrieval.hybrid import BM25Index
from app.retrieval.pipeline import RetrievalConfig, Retriever
from app.retrieval.store import LocalVectorStore, QdrantVectorStore, VectorStore
from app.workbench import Workbench


class Service:
    """Composition root. One instance per process, thread-safe for reads."""

    def __init__(self, settings: Settings | None = None) -> None:
        # make `.env` provider keys visible even when constructed directly
        load_env_file()
        self.settings = settings or get_settings()
        self.embedder: Embedder = build_embedder(
            self.settings.embedding_provider,
            self.settings.embedding_model,
            self.settings.embedding_dim,
            self.settings.ollama_url,
        )
        self.llm: LLMClient = build_llm(
            self.settings.llm_provider,
            self.settings.llm_model,
            self.settings.ollama_url,
            self.settings.max_context_tokens,
        )
        self.reranker: Reranker = LexicalReranker()
        self.store: VectorStore = self._build_store()
        self.bm25 = BM25Index()
        self.retriever = Retriever(
            store=self.store,
            embedder=self.embedder,
            settings=self.settings,
            bm25=self.bm25,
            reranker=self.reranker,
        )
        self.generator = Generator(self.llm, self.settings)
        self.ingestor = Ingestor(self.store, self.embedder, self.settings)
        self.tracer = Tracer(
            log_path=self.settings.index_dir / "traces.jsonl",
            max_bytes=self.settings.trace_max_bytes,
            backups=self.settings.trace_backups,
            include_content=self.settings.trace_content,
        )
        self.workbench = Workbench(self.settings)
        self._write_lock = threading.Lock()
        self._read_lock = threading.Lock()
        self._load()

    def _build_store(self) -> VectorStore:
        if self.settings.vector_store == "qdrant":
            store = QdrantVectorStore(
                url=self.settings.qdrant_url,
                collection=self.settings.qdrant_collection,
                dim=self.settings.embedding_dim,
                path=self.settings.index_dir,
                embedding_id=f"{self.settings.embedding_provider}:{self.settings.embedding_model}",
                api_key=(
                    self.settings.qdrant_api_key.get_secret_value()
                    if self.settings.qdrant_api_key
                    else None
                ),
            )
            store.load()
            return store
        local_store = LocalVectorStore(
            self.settings.index_dir,
            self.settings.embedding_dim,
            embedding_id=f"{self.settings.embedding_provider}:{self.settings.embedding_model}",
        )
        local_store.load()
        return local_store

    def _load(self) -> None:
        if not isinstance(self.store, LocalVectorStore):
            raise TypeError("transactional store required")
        self._publish_reader(self.store.snapshot())

    def _publish_reader(self, store: LocalVectorStore) -> None:
        bm25 = BM25Index()
        retriever = Retriever(
            store, self.embedder, self.settings, bm25=bm25, reranker=self.reranker
        )
        retriever.rebuild_bm25()
        self.bm25 = bm25
        # One assignment publishes the vector/lexical pair.
        self.retriever = retriever

    def _reader(self) -> Retriever:
        with self._read_lock:
            old = self.retriever.store
            if not isinstance(old, LocalVectorStore):
                raise TypeError("transactional store required")
            refreshed = old.snapshot()
            refreshed.load()
            if refreshed.generation != old.generation:
                self._publish_reader(refreshed)
            return self.retriever

    def ingest(self, force: bool = False, limit: int | None = None) -> IngestStats:
        if not self._write_lock.acquire(blocking=False):
            raise BusyError("ingestion already running")
        try:
            with deadline(self.settings.ingestion_timeout_seconds):
                stats = self.ingestor.run(force=force, limit=limit)
            self._reader()
            # Index publication remains successful if auxiliary history cannot be saved.
            with suppress(OSError, BusyError):
                self.workbench.record_ingestion(stats.summary(), force)
            return stats
        finally:
            self._write_lock.release()

    def _admit(self, stack: ExitStack) -> None:
        directory = self.settings.index_dir.with_name(self.settings.index_dir.name + ".admission")
        # These leases apply across worker processes, including timed-out HTTP requests
        # whose cooperative provider operation has not finished yet.
        for slot in range(self.settings.max_concurrent_queries):
            try:
                stack.enter_context(process_lock(directory / f"query-{slot}.lock"))
                break
            except BusyError:
                continue
        else:
            raise BusyError("query capacity exhausted")
        with process_lock(directory / "rate.lock"):
            path = directory / "rate.json"
            try:
                times = json.loads(path.read_text())
            except (OSError, ValueError):
                times = []
            now = time.time()
            times = [t for t in times if now - 60 < t <= now]
            if len(times) >= self.settings.requests_per_minute:
                raise BusyError("query quota exhausted")
            path.write_text(json.dumps([*times, now]))

    def ask(
        self,
        question: str,
        top_k: int | None = None,
        config: RetrievalConfig | None = None,
        trace: bool = True,
        prompt_variant: str | None = None,
        history: list[tuple[str, str]] | None = None,
    ) -> tuple[GenerationResult, TraceRecord]:
        if not question.strip() or len(question) > 2000:
            raise ValueError("question must contain 1 to 2000 nonblank characters")
        if top_k is not None and not 1 <= top_k <= 20:
            raise ValueError("top_k must be between 1 and 20")
        started = time.perf_counter()
        try:
            with ExitStack() as stack:
                if trace:
                    self._admit(stack)
                with deadline(self.settings.request_timeout_seconds):
                    return self._ask(question, top_k, config, trace, prompt_variant, history)
        except Exception as exc:
            if trace:
                self.tracer.record(
                    TraceRecord(
                        trace_id=uuid.uuid4().hex[:16],
                        question=question,
                        answer="",
                        found=False,
                        prompt_variant=prompt_variant or self.settings.prompt_variant,
                        latency_ms=(time.perf_counter() - started) * 1000,
                        error=type(exc).__name__,
                        answer_status="generation_failed",
                        model=self.settings.llm_model,
                    )
                )
            raise

    def _ask(
        self,
        question: str,
        top_k: int | None = None,
        config: RetrievalConfig | None = None,
        trace: bool = True,
        prompt_variant: str | None = None,
        history: list[tuple[str, str]] | None = None,
    ) -> tuple[GenerationResult, TraceRecord]:
        trace_id = uuid.uuid4().hex[:16]
        started = time.perf_counter()
        config = config or RetrievalConfig.from_settings(self.settings, top_k)

        # Earlier user turns anchor follow-ups such as "what about its limitations?".
        # Assistant prose is never used as retrieval evidence.
        anchors = [content[-600:] for role, content in (history or []) if role == "user"][-2:]
        retrieval_question = question + (
            "\nPrevious questions: " + "\n".join(anchors) if anchors else ""
        )
        retrieval = self._reader().retrieve(retrieval_question, config)
        remaining_seconds()
        gen_started = time.perf_counter()
        result = self.generator.generate(
            question,
            retrieval.chunks,
            variant=prompt_variant,
            history=history,
        )
        remaining_seconds()
        generation_ms = (time.perf_counter() - gen_started) * 1000
        total_ms = (time.perf_counter() - started) * 1000

        record = TraceRecord(
            trace_id=trace_id,
            question=question,
            answer=result.answer,
            found=result.found,
            prompt_variant=result.prompt_variant,
            retrieved=[
                {
                    "chunk_id": c.chunk.chunk_id,
                    "doc": c.chunk.title,
                    "section": c.chunk.section,
                    "score": round(c.score, 4),
                    "vector_score": None if c.vector_score is None else round(c.vector_score, 4),
                    "bm25_score": None if c.bm25_score is None else round(c.bm25_score, 4),
                    "rerank_score": None if c.rerank_score is None else round(c.rerank_score, 4),
                }
                for c in retrieval.chunks
            ],
            stage_counts=retrieval.stages,
            citations=[c.chunk_id for c in result.citations],
            latency_ms=total_ms,
            retrieval_latency_ms=retrieval.latency_ms,
            generation_latency_ms=generation_ms,
            input_tokens=result.usage_input_tokens,
            output_tokens=result.usage_output_tokens,
            # the offline stub's token counts are synthetic, so pricing them
            # would produce a fabricated cost figure
            cost_usd=(
                None
                if self.settings.llm_provider in {"fake", "ollama"}
                else estimate_cost(
                    self.settings.llm_model,
                    result.usage_input_tokens,
                    result.usage_output_tokens,
                )
            ),
            model=self.settings.llm_model,
            error=result.parse_error,
            answer_status=result.status,
        )
        if trace:
            self.tracer.record(record)
        return result, record

    def stale_index_notice(self) -> str | None:
        """Human-readable warning if an incompatible index was set aside at startup."""
        store = self.store
        reason = getattr(store, "quarantined_reason", None)
        dest = getattr(store, "quarantined_to", None)
        if not reason:
            return None
        return (
            f"The existing index could not be used ({reason}). It was moved to "
            f"{dest} and an empty index is being served. Run ingestion to rebuild."
        )

    def health(self) -> dict[str, object]:
        return {
            "status": "ok",
            "chunks": self.retriever.store.count(),
            "embedding_provider": self.settings.embedding_provider,
            "llm_provider": self.settings.llm_provider,
            "vector_store": self.settings.vector_store,
            "hybrid": self.settings.enable_hybrid,
            "rerank": self.settings.enable_rerank,
            "prompt_variant": self.settings.prompt_variant,
        }

    def readiness(self) -> dict[str, object]:
        reader = self._reader()
        chunks = reader.store.count()
        warning: str | None = None
        if not chunks:
            warning = (
                "The documentation index is empty. Open Index and choose Ingest changes. "
                "Docker uses a separate index volume from local development."
            )
        elif not (self.settings.api_key or self.settings.admin_api_key):
            warning = "API credentials are not configured on the server."
        elif "mistral" in (
            self.settings.embedding_provider,
            self.settings.llm_provider,
        ) and not os.environ.get("MISTRAL_API_KEY"):
            warning = "The configured Mistral provider is missing its server API key."
        else:
            for provider, model, capability, label in (
                (
                    self.settings.embedding_provider,
                    self.settings.embedding_model,
                    "embedding",
                    "embedding",
                ),
                (self.settings.llm_provider, self.settings.llm_model, "completion", "chat"),
            ):
                if provider != "ollama":
                    continue
                try:
                    with deadline(5):
                        capable = check_ollama_model(self.settings.ollama_url, model, capability)
                    if not capable:
                        warning = (
                            f"The configured Ollama {label} model does not support {capability}."
                        )
                except ProviderError as exc:
                    # ProviderError is created locally; never return provider payloads or secrets.
                    if "Cannot connect to Ollama" in str(exc):
                        warning = (
                            "Cannot reach Ollama. Start it and check the API connection. "
                            "For Docker, Ollama must accept connections from the container."
                        )
                    elif "Model not found" in str(exc):
                        warning = (
                            f"The configured Ollama {label} model is not installed. "
                            "Install it in Ollama."
                        )
                    else:
                        warning = (
                            f"Ollama could not confirm the configured {label} model. "
                            "Check its server logs."
                        )
                except TimeoutError:
                    warning = "Ollama did not respond to the readiness check within five seconds."
                if warning:
                    break
            if (
                not warning
                and isinstance(reader.store, QdrantVectorStore)
                and reader.store.remote_count() != chunks
            ):
                warning = "The remote vector store does not match the active documentation index."
        payload = self.health()
        payload["chunks"] = chunks
        payload["status"] = "not_ready" if warning else "ready"
        payload["warning"] = warning
        return payload

    def close(self) -> None:
        self.workbench.close()
        if isinstance(self.store, QdrantVectorStore):
            self.store.close()


_service: Service | None = None
_service_lock = threading.Lock()


def get_service() -> Service:
    global _service
    if _service is None:
        with _service_lock:
            if _service is None:
                _service = Service()
    return _service


def reset_service() -> None:
    """Test hook: drop the cached singleton."""
    global _service
    with _service_lock:
        _service = None
