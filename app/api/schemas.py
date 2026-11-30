"""Pydantic request/response schemas for the public API."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=2000)


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    top_k: int | None = Field(default=None, ge=1, le=20)
    history: list[ChatMessage] = Field(default_factory=list, max_length=8)

    @field_validator("history")
    @classmethod
    def bounded_history(cls, value: list[ChatMessage]) -> list[ChatMessage]:
        if sum(len(m.content.encode("utf-8")) for m in value) > 6000:
            raise ValueError("conversation history must fit within 6000 UTF-8 bytes")
        return value

    # optional per-request feature overrides (useful for demos + eval)
    hybrid: bool | None = None
    rerank: bool | None = None
    prompt_variant: str | None = Field(default=None, pattern="^(basic|grounded|strict)$")

    @field_validator("question")
    @classmethod
    def nonblank_question(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("question must not be blank")
        return value.strip()


class CitationModel(BaseModel):
    doc: str
    section: str
    chunk_id: str
    score: float
    doc_path: str = ""
    reference_id: str = ""


class UsageModel(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0
    # None when the provider has no known pricing (e.g. the offline stub)
    cost_usd: float | None = None
    cost_scope: str = "successful_llm_completion_only_excludes_embeddings_retries_and_failures"


class RetrievedChunkModel(BaseModel):
    chunk_id: str
    doc: str
    section: str
    score: float
    rank: int


class AskResponse(BaseModel):
    answer_status: Literal[
        "answered", "insufficient_context", "generation_failed", "no_context"
    ] = "answered"
    validation_error: str | None = None
    answer: str
    citations: list[CitationModel] = []
    found: bool
    confidence: float = 0.0
    latency_ms: float = 0.0
    retrieval_latency_ms: float = 0.0
    usage: UsageModel = UsageModel()
    trace_id: str = ""
    prompt_variant: str = "grounded"
    retrieved: list[RetrievedChunkModel] = []


class IngestRequest(BaseModel):
    force: bool = False
    limit: int | None = Field(default=None, ge=1)


class IngestResponse(BaseModel):
    docs_seen: int
    docs_changed: int
    docs_skipped: int
    docs_empty: int = 0
    docs_failed: int
    docs_removed: int = 0
    chunks_created: int
    chunks_dropped: int
    chunks_written: int
    vectors_embedded: int
    latency_ms: float
    quality: dict[str, object] | None = None
    errors: list[str] = []


class HealthResponse(BaseModel):
    status: str
    warning: str | None = None
    chunks: int
    embedding_provider: str
    llm_provider: str
    vector_store: str
    hybrid: bool
    rerank: bool
    prompt_variant: str


class SourceResponse(BaseModel):
    chunk_id: str
    doc: str
    doc_path: str
    section: str
    text: str
