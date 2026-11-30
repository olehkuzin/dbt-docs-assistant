"""FastAPI routes."""

from __future__ import annotations

import hmac
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.api.schemas import (
    AskRequest,
    AskResponse,
    CitationModel,
    HealthResponse,
    IngestRequest,
    IngestResponse,
    RetrievedChunkModel,
    SourceResponse,
    UsageModel,
)
from app.locking import BusyError
from app.service import Service, get_service

router = APIRouter()
bearer = HTTPBearer(
    auto_error=False,
    scheme_name="BearerAuth",
    description="Paste the query or admin API key only. Do not include the Bearer prefix.",
)


def _service() -> Service:
    return get_service()


async def authorize(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> None:
    settings = _service().settings
    keys = [k.get_secret_value() for k in (settings.api_key, settings.admin_api_key) if k]
    _check_key("Bearer " + credentials.credentials if credentials else None, keys)


async def administrator(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> None:
    key = _service().settings.admin_api_key
    _check_key(
        "Bearer " + credentials.credentials if credentials else None,
        [key.get_secret_value()] if key else [],
    )


def _check_key(authorization: str | None, keys: list[str]) -> None:
    if not keys:
        raise HTTPException(503, "API credentials are not configured")
    token = authorization.removeprefix("Bearer ") if authorization else ""
    if (
        not authorization
        or not authorization.startswith("Bearer ")
        or not any(hmac.compare_digest(token.encode(), key.encode()) for key in keys)
    ):
        raise HTTPException(401, "invalid credentials", headers={"WWW-Authenticate": "Bearer"})


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse.model_validate(_service().health())


@router.get("/ready", response_model=HealthResponse)
async def ready(response: Response) -> HealthResponse:
    try:
        payload = await run_in_threadpool(_service().readiness)
    except Exception:
        payload = _service().health()
        payload["status"] = "not_ready"
        payload["warning"] = "A readiness check failed. Check the API logs for diagnostics."
    if payload["status"] != "ready":
        response.status_code = 503
    return HealthResponse.model_validate(payload)


@router.post("/ask", response_model=AskResponse, dependencies=[Depends(authorize)])
async def ask(request: AskRequest) -> AskResponse:
    service = _service()
    if not service.settings.allow_basic_api and (
        request.prompt_variant == "basic"
        or (request.prompt_variant is None and service.settings.prompt_variant == "basic")
    ):
        raise HTTPException(403, "basic prompts are disabled for the public API")
    if (await run_in_threadpool(service._reader)).store.count() == 0:
        raise HTTPException(status_code=503, detail="index is empty; run POST /ingest first")

    config = None
    if request.hybrid is not None or request.rerank is not None:
        from app.retrieval.pipeline import RetrievalConfig

        config = RetrievalConfig.from_settings(service.settings, request.top_k)
        if request.hybrid is not None:
            config.enable_hybrid = request.hybrid
        if request.rerank is not None:
            config.enable_rerank = request.rerank

    try:
        # Retrieval and generation are synchronous (httpx, numpy) and would block
        # the event loop for every other request. Offload to a worker thread.
        result, trace = await run_in_threadpool(
            service.ask,
            request.question,
            top_k=request.top_k,
            config=config,
            # pass the variant per call; never mutate shared singleton state
            prompt_variant=request.prompt_variant,
            history=[(str(m.role), m.content) for m in request.history] or None,
        )
    except BusyError as exc:
        raise HTTPException(
            429, "query capacity or quota exhausted", headers={"Retry-After": "60"}
        ) from exc
    except TimeoutError as exc:
        raise HTTPException(504, "query deadline exceeded") from exc
    except Exception as exc:
        raise HTTPException(502, "query failed; consult service logs") from exc

    retrieved: list[RetrievedChunkModel] = []
    for item in trace.retrieved:
        retrieved.append(
            RetrievedChunkModel(
                chunk_id=item["chunk_id"],
                doc=item["doc"],
                section=item["section"],
                score=item["score"],
                rank=len(retrieved) + 1,
            )
        )

    return AskResponse(
        answer_status=result.status,
        validation_error=result.parse_error,
        # An abstention never ships text: strict mode downgrades an uncited answer
        # to found=false but keeps it on the result (and in the trace) for
        # debugging. Clients only ever see answers that passed the citation check.
        answer=result.answer if result.found else "",
        found=result.found,
        citations=[
            CitationModel(
                doc=c.doc,
                section=c.section,
                chunk_id=c.chunk_id,
                score=c.score,
                doc_path=c.doc_path,
                reference_id=c.reference_id,
            )
            for c in result.citations
        ],
        confidence=result.confidence,
        latency_ms=round(trace.latency_ms, 1),
        retrieval_latency_ms=round(trace.retrieval_latency_ms, 1),
        usage=UsageModel(
            input_tokens=trace.input_tokens,
            output_tokens=trace.output_tokens,
            cost_usd=None if trace.cost_usd is None else round(trace.cost_usd, 6),
        ),
        trace_id=trace.trace_id,
        prompt_variant=trace.prompt_variant,
        retrieved=retrieved,
    )


@router.post("/ingest", response_model=IngestResponse, dependencies=[Depends(administrator)])
async def ingest(request: IngestRequest) -> IngestResponse:
    try:
        stats = await run_in_threadpool(_service().ingest, force=request.force, limit=request.limit)
    except BusyError as exc:
        raise HTTPException(409, "ingestion already running") from exc
    except TimeoutError as exc:
        raise HTTPException(504, "ingestion deadline exceeded") from exc
    except Exception as exc:
        raise HTTPException(500, "ingestion failed; consult service logs") from exc
    payload = stats.summary()
    return IngestResponse(**payload)  # type: ignore[arg-type]


@router.get("/traces", dependencies=[Depends(administrator)])
async def traces(limit: Annotated[int, Query(ge=0, le=500)] = 20) -> dict[str, object]:
    service = _service()
    return {
        "stats": service.tracer.stats(),
        "recent": [t.to_dict() for t in service.tracer.recent(limit)],
    }


@router.get("/sources/{chunk_id}", response_model=SourceResponse, dependencies=[Depends(authorize)])
async def source(chunk_id: Annotated[str, Path(min_length=1, max_length=128)]) -> SourceResponse:
    def read() -> SourceResponse:
        chunk = _service()._reader().store.get_chunk(chunk_id)
        if chunk is None:
            raise HTTPException(404, "source is no longer in the active index; ask again")
        return SourceResponse(
            chunk_id=chunk.chunk_id,
            doc=chunk.title,
            doc_path=chunk.doc_path,
            section=chunk.section,
            text=chunk.text,
        )

    return await run_in_threadpool(read)
