"""Offline browser-client protocol and failure handling."""

from __future__ import annotations

import httpx
import pytest
from app.frontend.client import Answer, APIError, RAGClient, export_answer


def payload() -> dict:
    return {
        "answer": "Models transform data. [c1]",
        "found": True,
        "latency_ms": 1500,
        "citations": [
            {"doc": "Models", "section": "SQL", "doc_path": "models.md", "chunk_id": "abc"}
        ],
        "retrieved": [{"rank": 1, "doc": "Models", "section": "SQL"}],
    }


def test_frontend_sends_token_in_header_and_question_once() -> None:
    requests = []

    def handle(request):
        requests.append(request)
        assert request.headers["authorization"] == "Bearer private-test-token"
        assert "private-test-token" not in str(request.url)
        return httpx.Response(200, json=payload())

    client = RAGClient("http://test", "private-test-token", httpx.MockTransport(handle))
    answer = client.ask(" models ", 5)
    assert answer.found and answer.citations[0].doc_path == "models.md"
    assert len(requests) == 1 and requests[0].url.path == "/ask"
    assert "Models transform data." in export_answer("models", answer)


@pytest.mark.parametrize(
    "code,expected",
    [
        (401, "API key"),
        (404, "changed"),
        (429, "busy"),
        (502, "Ollama"),
        (503, "not ready"),
        (504, "too long"),
    ],
)
def test_frontend_errors_are_actionable_without_leaking_server_details(
    code: int, expected: str
) -> None:
    transport = httpx.MockTransport(
        lambda request: httpx.Response(code, json={"detail": "private provider error"})
    )
    with pytest.raises(APIError, match=expected) as error:
        RAGClient("http://test", "private", transport).ask("models", 5)
    assert "private provider error" not in str(error.value)


def test_frontend_preserves_not_ready_and_handles_source_text() -> None:
    def handle(request):
        if request.url.path == "/ready":
            return httpx.Response(503, json={"status": "not_ready", "chunks": 0})
        return httpx.Response(200, json={"text": "Original SQL passage"})

    client = RAGClient("http://test", "key", httpx.MockTransport(handle))
    assert client.status().status == "not_ready"
    assert client.source("abc") == "Original SQL passage"


def test_blank_questions_and_bad_urls_do_not_send_requests() -> None:
    transport = httpx.MockTransport(lambda request: pytest.fail("unexpected request"))
    with pytest.raises(APIError):
        RAGClient("http://test", "key", transport).ask(" ", 5)
    with pytest.raises(APIError):
        RAGClient("http://test", "key", transport).ask("models", 0)
    with pytest.raises(APIError):
        RAGClient("http://user:secret@test", "key")


def test_frontend_rejects_malformed_answers() -> None:
    with pytest.raises(APIError):
        Answer.from_payload({"found": "false"})
