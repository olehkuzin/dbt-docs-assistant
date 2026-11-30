"""Authenticated read models for the four-page documentation workbench."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool

from app.api.routes import _service, administrator, authorize
from app.locking import BusyError
from app.retrieval.store import LocalVectorStore

router = APIRouter()


@router.get("/workspace", dependencies=[Depends(authorize)])
async def workspace() -> dict[str, Any]:
    def read() -> dict[str, Any]:
        service = _service()
        store = service._reader().store
        docs = len(store.manifest_data["docs"]) if isinstance(store, LocalVectorStore) else 0
        settings = service.settings
        return {
            "chunks": store.count(),
            "documents": docs,
            "embedding_provider": settings.embedding_provider,
            "embedding_model": settings.embedding_model,
            "embedding_dim": settings.embedding_dim,
            "llm_provider": settings.llm_provider,
            "llm_model": settings.llm_model,
            "vector_store": settings.vector_store,
            "hybrid": settings.enable_hybrid,
            "rerank": settings.enable_rerank,
            "prompt_variant": settings.prompt_variant,
            "top_k": settings.default_top_k,
            "generation": store.generation if isinstance(store, LocalVectorStore) else "",
            "trace_content": settings.trace_content,
            "runs": service.workbench.ingestion_runs(),
        }

    return await run_in_threadpool(read)


@router.get("/evaluations", dependencies=[Depends(administrator)])
async def evaluation() -> dict[str, Any]:
    try:
        return await run_in_threadpool(_service().workbench.evaluation)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        raise HTTPException(
            503, "Saved evaluation report is unreadable. Run an offline evaluation."
        ) from exc


@router.get("/evaluations/run", dependencies=[Depends(administrator)])
async def evaluation_status() -> dict[str, object]:
    return await run_in_threadpool(_service().workbench.evaluation_status)


@router.post("/evaluations/run", status_code=202, dependencies=[Depends(administrator)])
async def run_evaluation() -> dict[str, object]:
    try:
        return await run_in_threadpool(_service().workbench.start_evaluation)
    except BusyError as exc:
        raise HTTPException(409, "An offline evaluation is already running.") from exc
    except OSError as exc:
        raise HTTPException(503, "The offline evaluation process could not start.") from exc
