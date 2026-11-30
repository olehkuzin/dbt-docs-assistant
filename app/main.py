"""FastAPI application factory."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.api.middleware import RequestLimits
from app.api.routes import router
from app.api.workbench import router as workbench_router
from app.service import get_service


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    service = get_service()  # warm the pipeline at startup
    try:
        yield
    finally:
        service.close()


def create_app() -> FastAPI:
    app = FastAPI(
        title="dbt docs RAG service",
        version="0.1.0",
        description="Cited answers over the dbt documentation corpus.",
        lifespan=lifespan,
    )
    app.add_middleware(RequestLimits)
    app.include_router(router)
    app.include_router(workbench_router)
    # Browser requests share an origin with the API in a built deployment.
    app.include_router(router, prefix="/api", include_in_schema=False)
    app.include_router(workbench_router, prefix="/api", include_in_schema=False)

    frontend = Path(__file__).resolve().parent / "web_dist"
    if frontend.is_dir():
        app.mount("/app", StaticFiles(directory=frontend, html=True), name="frontend")

    @app.get("/")
    async def root() -> dict[str, str]:
        return {"service": "rag-service", "docs": "/docs", "health": "/health"}

    return app


app = create_app()
