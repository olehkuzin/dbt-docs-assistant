"""OpenRouter provider adapters, exercised without network access via httpx mocks.

These verify request shaping, dimension validation, normalisation, usage
plumbing and retry semantics — the parts most likely to break against a real API.
"""

from __future__ import annotations

import numpy as np
import pytest
from app.providers import (
    OpenRouterEmbedder,
    OpenRouterLLM,
    ProviderError,
    _post_with_retry,
    build_embedder,
    build_llm,
)


class _FakeResponse:
    def __init__(self, payload: dict, status: int = 200) -> None:
        self._payload = payload
        self.status_code = status

    def json(self) -> dict:
        return self._payload

    def raise_for_status(self) -> None:
        import httpx

        if self.status_code >= 400:
            request = httpx.Request("POST", "https://openrouter.ai/api")
            raise httpx.HTTPStatusError(
                f"status {self.status_code}",
                request=request,
                response=httpx.Response(self.status_code, request=request),
            )


def _embedding_payload(vectors: list[list[float]], reverse: bool = False) -> dict:
    data = [{"index": i, "embedding": v} for i, v in enumerate(vectors)]
    if reverse:
        data = data[::-1]  # the API may return out of order; adapters must sort
    return {"data": data, "model": "openai/text-embedding-3-small", "usage": {"total_tokens": 5}}


def test_embedder_requests_expected_payload(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    captured: dict = {}

    def fake_post(url: str, headers: dict, json: dict, **kwargs) -> _FakeResponse:
        captured.update(url=url, headers=headers, json=json)
        return _FakeResponse(_embedding_payload([[1.0, 0.0]]))

    monkeypatch.setattr("app.providers._bounded_post", fake_post)
    emb = OpenRouterEmbedder(dim=2)
    emb.embed_documents(["hello"])

    assert captured["url"] == "https://openrouter.ai/api/v1/embeddings"
    assert captured["json"]["dimensions"] == 2
    assert captured["json"]["encoding_format"] == "float"
    assert captured["headers"]["Authorization"] == "Bearer test-key"
    assert captured["json"]["model"] == "openai/text-embedding-3-small"
    assert captured["json"]["input"] == ["hello"]


def test_embedder_sorts_by_index_and_normalises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    # two unnormalised vectors, returned in reverse order
    monkeypatch.setattr(
        "app.providers._bounded_post",
        lambda *a, **k: _FakeResponse(_embedding_payload([[3.0, 0.0], [0.0, 4.0]], reverse=True)),
    )
    emb = OpenRouterEmbedder(dim=2)
    out = emb.embed_documents(["first", "second"])

    # sorted back into input order, then L2-normalised
    assert np.allclose(out[0], [1.0, 0.0])
    assert np.allclose(out[1], [0.0, 1.0])
    assert np.allclose(np.linalg.norm(out, axis=1), 1.0)


def test_embedder_rejects_dimension_mismatch(monkeypatch: pytest.MonkeyPatch) -> None:
    """A provider/dim mismatch must fail loudly, not corrupt the index."""
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setattr(
        "app.providers._bounded_post",
        lambda *a, **k: _FakeResponse(_embedding_payload([[1.0] * 1024])),
    )
    emb = OpenRouterEmbedder(dim=512)  # configured 512, model returns 1024
    with pytest.raises(ProviderError, match="dim mismatch"):
        emb.embed_documents(["x"])


def test_embedder_empty_input_makes_no_request(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*a, **k):
        raise AssertionError("should not call the API for empty input")

    monkeypatch.setattr("app.providers._bounded_post", boom)
    out = OpenRouterEmbedder(dim=8).embed_documents([])
    assert out.shape == (0, 8)


def test_embedder_batches_large_inputs(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    calls: list[int] = []

    def fake_post(url: str, headers: dict, json: dict, **kwargs) -> _FakeResponse:
        calls.append(len(json["input"]))
        return _FakeResponse(_embedding_payload([[1.0, 0.0] for _ in json["input"]]))

    monkeypatch.setattr("app.providers._bounded_post", fake_post)
    emb = OpenRouterEmbedder(dim=2)
    out = emb.embed_documents([f"doc {i}" for i in range(OpenRouterEmbedder.MAX_BATCH + 5)])

    assert calls == [OpenRouterEmbedder.MAX_BATCH, 5]
    assert out.shape == (OpenRouterEmbedder.MAX_BATCH + 5, 2)


def test_embedder_requires_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="OPENROUTER_API_KEY"):
        OpenRouterEmbedder(dim=2).embed_query("x")


def test_llm_shapes_request_and_reads_usage(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    captured: dict = {}

    def fake_post(url: str, headers: dict, json: dict, **kwargs) -> _FakeResponse:
        captured.update(url=url, headers=headers, json=json)
        return _FakeResponse(
            {
                "choices": [{"message": {"content": '{"found": false, "answer": ""}'}}],
                "usage": {"prompt_tokens": 11, "completion_tokens": 7},
            }
        )

    monkeypatch.setattr("app.providers._bounded_post", fake_post)
    text, in_tok, out_tok = OpenRouterLLM(model="openai/gpt-4o-mini").complete(
        system="sys", user="usr", max_tokens=128
    )

    assert captured["json"]["model"] == "openai/gpt-4o-mini"
    assert captured["json"]["response_format"] == {"type": "json_object"}
    assert captured["url"] == "https://openrouter.ai/api/v1/chat/completions"
    assert captured["headers"]["Authorization"] == "Bearer test-key"
    assert captured["json"]["provider"] == {"require_parameters": True}
    assert captured["json"]["stream"] is False
    assert captured["json"]["temperature"] == 0.0 and captured["json"]["top_p"] == 1.0
    assert captured["json"]["messages"][0] == {"role": "system", "content": "sys"}
    assert captured["json"]["messages"][1] == {"role": "user", "content": "usr"}
    assert text.startswith("{") and "found" in text
    assert (in_tok, out_tok) == (11, 7)


def test_llm_rejects_null_content(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setattr(
        "app.providers._bounded_post",
        lambda *a, **k: _FakeResponse({"choices": [{"message": {"content": None}}], "usage": {}}),
    )
    with pytest.raises(ProviderError, match="complete text answer"):
        OpenRouterLLM(model="m").complete(system="s", user="u", max_tokens=8)


def test_post_retries_on_429_then_succeeds(monkeypatch: pytest.MonkeyPatch) -> None:
    """429 is transient: retry, then succeed. Backoff is real, so keep attempts low."""
    attempts: list[int] = []

    def fake_post(url: str, headers: dict, json: dict, **kwargs) -> _FakeResponse:
        attempts.append(1)
        if len(attempts) == 1:
            return _FakeResponse({}, status=429)
        return _FakeResponse({"ok": True})

    monkeypatch.setattr("app.providers._bounded_post", fake_post)
    resp = _post_with_retry("https://openrouter.ai/api/v1/x", {}, {})
    assert resp.json() == {"ok": True}
    assert len(attempts) == 2


def test_post_does_not_retry_on_400(monkeypatch: pytest.MonkeyPatch) -> None:
    attempts: list[int] = []

    def fake_post(url: str, headers: dict, json: dict, **kwargs) -> _FakeResponse:
        attempts.append(1)
        return _FakeResponse({}, status=400)

    monkeypatch.setattr("app.providers._bounded_post", fake_post)

    with pytest.raises(ProviderError):
        _post_with_retry("https://openrouter.ai/api/v1/x", {}, {})
    assert len(attempts) == 1  # client error: fail fast, no retries


def test_builders_wire_openrouter() -> None:
    assert isinstance(
        build_embedder("openrouter", "openai/text-embedding-3-small", 1536), OpenRouterEmbedder
    )
    assert isinstance(build_llm("openrouter", "openai/gpt-4o-mini"), OpenRouterLLM)


# --- actionable errors ----------------------------------------------------


def test_expired_key_produces_actionable_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """A 401 must explain itself, not surface as a raw httpx traceback."""
    monkeypatch.setenv("OPENROUTER_API_KEY", "expired-key")

    class Unauthorized(_FakeResponse):
        def __init__(self) -> None:
            super().__init__({"detail": "Your API key expired on 2026-11-21."}, status=401)

    monkeypatch.setattr("app.providers._bounded_post", lambda *a, **k: Unauthorized())
    with pytest.raises(ProviderError) as info:
        OpenRouterEmbedder(dim=2).embed_query("x")

    msg = str(info.value)
    assert "401" in msg
    assert "expired" in msg
    assert "OPENROUTER_API_KEY" in msg  # names the thing to fix
    assert "openrouter.ai/settings/keys" in msg  # says where


def test_402_mentions_billing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "k")
    monkeypatch.setattr(
        "app.providers._bounded_post", lambda *a, **k: _FakeResponse({}, status=402)
    )
    with pytest.raises(ProviderError, match="credit"):
        OpenRouterEmbedder(dim=2).embed_query("x")


def test_404_points_at_model_config(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "k")
    monkeypatch.setattr(
        "app.providers._bounded_post", lambda *a, **k: _FakeResponse({}, status=404)
    )
    with pytest.raises(ProviderError, match=r"RAG_(LLM|EMBEDDING)_MODEL"):
        OpenRouterLLM(model="nope").complete(system="s", user="u", max_tokens=8)


def test_provider_error_is_not_retried(monkeypatch: pytest.MonkeyPatch) -> None:
    """401 must fail immediately; retrying a bad key just wastes time."""
    monkeypatch.setenv("OPENROUTER_API_KEY", "k")
    calls: list[int] = []

    def fake_post(*a, **k):
        calls.append(1)
        return _FakeResponse({}, status=401)

    monkeypatch.setattr("app.providers._bounded_post", fake_post)
    with pytest.raises(ProviderError):
        OpenRouterEmbedder(dim=2).embed_query("x")
    assert len(calls) == 1


def test_openrouter_chunked_message_content_is_joined() -> None:
    """Only text chunks belong in the answer, never reasoning or reference chunks."""
    from app.providers import _message_text

    chunks = [
        {"type": "thinking", "thinking": [{"type": "text", "text": "internal"}]},
        {"type": "text", "text": '{"found": true, '},
        {"type": "text", "text": '"answer": "x"}'},
    ]
    assert _message_text(chunks) == '{"found": true, "answer": "x"}'
    assert _message_text("plain") == "plain"
    assert _message_text(None) == ""


def test_openrouter_truncated_empty_reply_is_a_provider_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A reasoning model that spends max_tokens thinking must not look like an abstention."""
    import httpx
    from app.providers import OpenRouterLLM, ProviderError

    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    body = {
        "choices": [
            {
                "finish_reason": "length",
                "message": {
                    "content": [{"type": "thinking", "thinking": [{"type": "text", "text": "..."}]}]
                },
            }
        ],
        "usage": {"prompt_tokens": 10, "completion_tokens": 1024},
    }
    monkeypatch.setattr(
        __import__("app.providers", fromlist=["_bounded_post"]),
        "_bounded_post",
        lambda *a, **k: httpx.Response(200, json=body, request=httpx.Request("POST", a[0])),
    )
    with pytest.raises(ProviderError, match="max_tokens"):
        OpenRouterLLM("openai/gpt-4o-mini").complete(system="s", user="u", max_tokens=1024)


def test_bounded_post_reads_a_complete_response(monkeypatch: pytest.MonkeyPatch) -> None:
    from contextlib import contextmanager

    import httpx
    from app.providers import _bounded_post

    @contextmanager
    def stream(*args, **kwargs):
        yield httpx.Response(200, json={"ok": True}, request=httpx.Request("POST", args[1]))

    monkeypatch.setattr(httpx, "stream", stream)
    assert _bounded_post("https://provider.test", {}, {}).json() == {"ok": True}


@pytest.mark.parametrize(
    "payload",
    [
        {"error": {"code": 502, "message": "private upstream error"}},
        {"data": []},
        _embedding_payload([[0.0, 0.0]]),
        _embedding_payload([[float("nan"), 1.0]]),
        {"data": [{"index": 1, "embedding": [1.0, 0.0]}]},
        {"data": [{"index": 0, "embedding": [1.0, 0.0]}] * 2},
        {"data": [{"index": 0, "embedding": "bad vector"}]},
        [],
    ],
)
def test_openrouter_rejects_invalid_embeddings(monkeypatch, payload) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setattr("app.providers._bounded_post", lambda *a, **k: _FakeResponse(payload))
    with pytest.raises(ProviderError):
        OpenRouterEmbedder(dim=2).embed_query("question")


@pytest.mark.parametrize(
    "payload",
    [
        {"error": {"code": 502, "message": "private upstream error"}},
        {"choices": []},
        {"choices": [{"message": {"content": "partial"}, "finish_reason": "length"}]},
        {"choices": [{"message": {"content": "partial"}, "finish_reason": "error"}]},
        {"choices": [{"message": {"content": "blocked"}, "finish_reason": "content_filter"}]},
        {"choices": [{"message": {"content": " "}, "finish_reason": "stop"}]},
        {"choices": [{"message": {"reasoning": "internal"}}]},
        [],
    ],
)
def test_openrouter_rejects_failed_or_incomplete_chat(monkeypatch, payload) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setattr("app.providers._bounded_post", lambda *a, **k: _FakeResponse(payload))
    with pytest.raises(ProviderError) as info:
        OpenRouterLLM("openai/gpt-4o-mini").complete(system="sys", user="usr", max_tokens=8)
    assert "private upstream error" not in str(info.value)


def test_openrouter_rejects_invalid_json(monkeypatch) -> None:
    import httpx

    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setattr(
        "app.providers._bounded_post", lambda *a, **k: httpx.Response(200, text="not JSON")
    )
    with pytest.raises(ProviderError, match="invalid JSON"):
        OpenRouterLLM("openai/gpt-4o-mini").complete(system="s", user="u", max_tokens=8)


@pytest.mark.parametrize("provider_field", ["embedding_provider", "llm_provider"])
def test_openrouter_readiness_requires_key_without_inference(service, monkeypatch, provider_field):
    service.settings = service.settings.model_copy(update={provider_field: "openrouter"})
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setattr(
        "app.providers._bounded_post", lambda *a, **k: pytest.fail("unexpected provider call")
    )
    assert "OpenRouter" in service.readiness()["warning"]
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    assert service.readiness()["status"] == "ready"


def test_openrouter_service_ingestion_and_answer_are_wired(settings, monkeypatch):
    import json

    from app.providers import HashEmbedder
    from app.service import Service

    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    hosted = settings.model_copy(
        update={
            "embedding_provider": "openrouter",
            "embedding_model": "openai/text-embedding-3-small",
            "llm_provider": "openrouter",
            "llm_model": "openai/gpt-4o-mini",
        }
    )
    routes = []

    def post(url, headers, json, **kwargs):
        assert headers["Authorization"] == "Bearer test-key"
        routes.append(url)
        if url.endswith("/embeddings"):
            vectors = HashEmbedder(hosted.embedding_dim).embed_documents(json["input"])
            return _FakeResponse(_embedding_payload(vectors.tolist()))
        return _FakeResponse(
            {
                "choices": [{"finish_reason": "stop", "message": {"content": response}}],
                "usage": {"prompt_tokens": 12, "completion_tokens": 6},
            }
        )

    response = json.dumps({"found": False, "answer": "", "citations": []})
    monkeypatch.setattr("app.providers._bounded_post", post)
    svc = Service(hosted)
    assert svc.ingest().chunks_written > 0
    result, trace = svc.ask("What are models?")
    assert not result.found and not result.parse_error
    assert (trace.input_tokens, trace.output_tokens) == (12, 6)
    assert trace.cost_usd is None
    assert svc.readiness()["status"] == "ready"
    assert "https://openrouter.ai/api/v1/chat/completions" in routes
