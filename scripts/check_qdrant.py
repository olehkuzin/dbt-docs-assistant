"""Opt-in Qdrant integration check. Creates and removes uniquely named collections."""

from __future__ import annotations

import sys
import tempfile
import time
import uuid
from pathlib import Path

import httpx
from app.config import Settings
from app.retrieval.store import QdrantVectorStore
from app.service import Service


def check(url: str) -> None:
    for attempt in range(20):
        try:
            httpx.get(url + "/", timeout=1).raise_for_status()
            break
        except httpx.HTTPError:
            if attempt == 19:
                raise
            time.sleep(0.25)
    collections: set[str] = set()
    with tempfile.TemporaryDirectory(prefix="rag-qdrant-check-") as directory:
        root = Path(directory)
        corpus = root / "corpus"
        corpus.mkdir()
        source = corpus / "models.md"
        source.write_text("# Models\n\nAlpha warehouse models transform source data with SQL.")
        settings = Settings(
            corpus_dir=corpus,
            index_dir=root / "index",
            vector_store="qdrant",
            qdrant_url=url,
            qdrant_collection="rag_ci_" + uuid.uuid4().hex,
            embedding_provider="hash",
            embedding_dim=64,
            llm_provider="fake",
        )
        service = Service(settings)
        assert isinstance(service.store, QdrantVectorStore)
        try:
            service.ingest()
            old = service.retriever.store
            assert isinstance(old, QdrantVectorStore)
            collections.add(old._collection_for(old.generation))
            assert service.ask("Alpha warehouse models")[0].found
            source.write_text("# Models\n\nBeta warehouse models transform data incrementally.")
            service.ingest()
            collections.add(service.store._collection_for(service.store.generation))
            assert old.generation != service.store.generation
            assert old.search(service.embedder.embed_query("Alpha"), 1)[0].chunk.text.startswith(
                "Alpha"
            )
            assert service.ask("Beta warehouse models")[0].found
            assert service.store.remote_count() == service.store.count()
        finally:
            service.close()
            with httpx.Client(base_url=url, timeout=10) as client:
                for name in collections:
                    client.delete("/collections/" + name).raise_for_status()
    print("Qdrant staging, old-reader consistency, query API and reload checks passed")


if __name__ == "__main__":
    check(sys.argv[1])
