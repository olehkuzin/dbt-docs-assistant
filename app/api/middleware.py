"""Bound request-body memory and HTTP wait time before expensive handlers."""

from __future__ import annotations

import asyncio

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.config import get_settings


class RequestLimits:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        settings = get_settings()
        body: list[Message] = []
        size = 0
        try:
            async with asyncio.timeout(10):
                while True:
                    msg = await receive()
                    if msg["type"] == "http.disconnect":
                        return
                    size += len(msg.get("body", b""))
                    if size > settings.max_request_bytes:
                        await JSONResponse({"detail": "request body too large"}, 413)(
                            scope, receive, send
                        )
                        return
                    body.append(msg)
                    if not msg.get("more_body", False):
                        break
        except TimeoutError:
            await JSONResponse({"detail": "request body timeout"}, 408)(scope, receive, send)
            return

        async def replay() -> Message:
            return body.pop(0) if body else await receive()

        started = False

        async def bounded_send(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        timeout = (
            settings.ingestion_timeout_seconds
            if scope["path"] in {"/ingest", "/api/ingest"}
            else settings.request_timeout_seconds
        )
        try:
            async with asyncio.timeout(timeout):
                await self.app(scope, replay, bounded_send)
        except TimeoutError:
            if not started:
                await JSONResponse({"detail": "request deadline exceeded"}, 504)(
                    scope, receive, send
                )
