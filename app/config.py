"""Validated application settings and one dotenv implementation."""

from __future__ import annotations

import hashlib
import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from dotenv import dotenv_values
from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def load_env_file(path: Path = Path(".env")) -> None:
    """Expose provider credentials using the same parser as pydantic-settings."""
    for key, value in dotenv_values(path).items():
        if value is not None and not key.startswith("RAG_"):
            os.environ.setdefault(key, value)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        env_prefix="RAG_",
        hide_input_in_errors=True,
    )
    corpus_dir: Path = Path("data/corpus")
    index_dir: Path = Path("data/index")
    vector_store: Literal["local", "qdrant"] = "local"
    qdrant_url: str = "http://localhost:6333"
    qdrant_collection: str = Field(default="dbt_docs", pattern=r"^[a-zA-Z0-9_-]+$")
    qdrant_api_key: SecretStr | None = None
    embedding_provider: Literal["hash", "openrouter", "ollama"] = "hash"
    embedding_model: str = "openai/text-embedding-3-small"
    embedding_dim: int = Field(default=512, ge=1, le=65536)
    llm_provider: Literal["fake", "openrouter", "ollama"] = "fake"
    llm_model: str = "openai/gpt-4o-mini"
    ollama_url: str = "http://127.0.0.1:11434"
    llm_max_tokens: int = Field(default=4096, ge=1, le=32768)
    chunk_max_chars: int = Field(default=1800, ge=32, le=32000)
    chunk_hard_max_chars: int = Field(default=32000, ge=32, le=128000)
    chunk_min_chars: int = Field(default=120, ge=1)
    chunk_overlap_chars: int = Field(default=200, ge=0)
    chunk_strategy: Literal["structure", "fixed"] = "structure"
    default_top_k: int = Field(default=5, ge=1, le=20)
    vector_candidates: int = Field(default=20, ge=1, le=200)
    bm25_candidates: int = Field(default=20, ge=1, le=200)
    rerank_candidates: int = Field(default=20, ge=1, le=200)
    rrf_k: int = Field(default=60, ge=1)
    enable_hybrid: bool = True
    enable_rerank: bool = False
    prompt_variant: Literal["basic", "grounded", "strict"] = "grounded"
    eval_report_dir: Path = Path("eval/reports")
    generation_repair_attempts: int = Field(default=1, ge=0, le=1)
    api_key: SecretStr | None = None
    admin_api_key: SecretStr | None = None
    allow_basic_api: bool = False
    max_concurrent_queries: int = Field(default=8, ge=1, le=100)
    requests_per_minute: int = Field(default=60, ge=1)
    request_timeout_seconds: float = Field(default=90, ge=1, le=600)
    ingestion_timeout_seconds: float = Field(default=1800, ge=1, le=7200)
    max_request_bytes: int = Field(default=16384, ge=1024, le=1048576)
    max_context_tokens: int = Field(default=12000, ge=256, le=32000)
    max_document_bytes: int = Field(default=2000000, ge=1024)
    trace_max_bytes: int = Field(default=5000000, ge=1024)
    trace_backups: int = Field(default=3, ge=1, le=10)
    trace_content: bool = False

    @model_validator(mode="after")
    def validate_ranges(self) -> Self:
        from urllib.parse import urlsplit

        parsed = urlsplit(self.ollama_url)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.hostname
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("ollama_url must be an HTTP(S) server URL")
        if parsed.username or parsed.password:
            raise ValueError("ollama_url must not contain credentials")
        corpus, index = self.corpus_dir.resolve(), self.index_dir.resolve()
        if corpus == index or corpus in index.parents or index in corpus.parents:
            raise ValueError("corpus_dir and index_dir must not overlap")
        if (
            self.api_key
            and self.admin_api_key
            and self.api_key.get_secret_value() == self.admin_api_key.get_secret_value()
        ):
            raise ValueError("query and admin keys must be different")
        if self.chunk_hard_max_chars < self.chunk_max_chars:
            raise ValueError("chunk_hard_max_chars must cover chunk_max_chars")
        if self.chunk_min_chars > self.chunk_max_chars:
            raise ValueError("chunk_min_chars must not exceed chunk_max_chars")
        if self.chunk_overlap_chars >= self.chunk_max_chars:
            raise ValueError("chunk_overlap_chars must be smaller than chunk_max_chars")
        for name in ("api_key", "admin_api_key"):
            key = getattr(self, name)
            if key is not None and len(key.get_secret_value()) < 24:
                raise ValueError(f"{name} must contain at least 24 characters")
        return self

    def ingestion_fingerprint(self) -> str:
        values = {
            k: getattr(self, k)
            for k in (
                "embedding_provider",
                "embedding_model",
                "embedding_dim",
                "chunk_strategy",
                "chunk_max_chars",
                "chunk_min_chars",
                "chunk_overlap_chars",
                "chunk_hard_max_chars",
            )
        }
        values["pipeline_version"] = 2
        return hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    load_env_file()
    return Settings()
