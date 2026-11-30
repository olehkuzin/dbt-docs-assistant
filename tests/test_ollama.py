"""Offline Ollama contracts for local Qwen embeddings and chat."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import httpx
import numpy as np
import pytest
from app.config import Settings
from app.providers import OllamaEmbedder, OllamaLLM, ProviderError, build_embedder, build_llm
from app.service import Service
from eval.run_eval import eval_settings


def response(payload: dict[str, object], status: int = 200) -> httpx.Response:
    return httpx.Response(
        status,
        content=json.dumps(payload).encode(),
        request=httpx.Request("POST", "http://ollama.test"),
    )


def test_embedding_request_shapes_prefix_and_normalization() -> None:
    requests = []

    def post(url, *, headers, json, **kwargs):
        requests.append((url, json, kwargs))
        assert headers == {}
        return response({"embeddings": [[3.0, 4.0] for _ in json["input"]]})

    embedder = OllamaEmbedder("qwen3-embedding:0.6b", 2, "http://localhost:11434/")
    with patch("app.providers._bounded_post", side_effect=post):
        docs = embedder.embed_documents(["first passage", "second passage"])
        query = embedder.embed_query("incremental models")
    assert docs.shape == (2, 2) and np.allclose(query, [0.6, 0.8])
    assert requests[0][0] == "http://localhost:11434/api/embed"
    assert requests[0][1]["input"] == ["first passage", "second passage"]
    assert requests[0][1]["truncate"] is False
    assert requests[0][2]["trust_env"] is False
    assert requests[1][1]["input"][0].startswith("Instruct:")
    assert requests[1][1]["input"][0].endswith("Query:incremental models")


def test_embedding_batches_and_empty_input() -> None:
    embedder = OllamaEmbedder("qwen3-embedding:0.6b", 2)

    def post(url, *, headers, json, **kwargs):
        return response({"embeddings": [[1.0, 0.0] for _ in json["input"]]})

    with patch("app.providers._bounded_post", side_effect=post) as request:
        assert embedder.embed_documents([]).shape == (0, 2)
        assert request.call_count == 0
        assert embedder.embed_documents(["text"] * 17).shape == (17, 2)
        assert request.call_count == 2


@pytest.mark.parametrize(
    "vectors", [[], [[1.0]], [[float("nan"), 1]], [[0.0, 0.0]], [[1.0, 0.0], [1.0, 0.0]]]
)
def test_invalid_vectors_fail_before_indexing(vectors: list[list[float]]) -> None:
    with (
        patch("app.providers._bounded_post", return_value=response({"embeddings": vectors})),
        pytest.raises(ProviderError),
    ):
        OllamaEmbedder("model", 2).embed_documents(["text"])


def test_local_chat_request_preserves_json_and_token_budget() -> None:
    data = {
        "done": True,
        "done_reason": "stop",
        "message": {"content": '{"found":false,"answer":"","citations":[]}', "thinking": "hidden"},
        "prompt_eval_count": 11,
        "eval_count": 7,
    }
    with patch("app.providers._bounded_post", return_value=response(data)) as request:
        raw, inputs, outputs = OllamaLLM("qwen3.6:latest", context_budget=12000).complete(
            system="system", user="user", max_tokens=4096
        )
    payload = request.call_args.kwargs["json"]
    assert request.call_args.args[0].endswith("/api/chat")
    assert payload["model"] == "qwen3.6:latest"
    assert payload["stream"] is False and payload["think"] is False and payload["format"] == "json"
    assert payload["options"]["num_predict"] == 4096
    assert payload["options"]["num_ctx"] == 16096
    assert (inputs, outputs) == (11, 7) and json.loads(raw)["found"] is False


@pytest.mark.parametrize(
    "data",
    [
        {"done": False, "message": {"content": "partial"}},
        {"done": True, "message": {}},
        {"done": True, "done_reason": "length", "message": {"content": "partial"}},
    ],
)
def test_local_chat_does_not_treat_truncation_as_abstention(data: dict[str, object]) -> None:
    with (
        patch("app.providers._bounded_post", return_value=response(data)),
        pytest.raises(ProviderError),
    ):
        OllamaLLM("qwen").complete(system="s", user="q", max_tokens=10)


def test_model_not_installed_has_actionable_error() -> None:
    with (
        patch("app.providers._bounded_post", return_value=response({}, 404)),
        pytest.raises(ProviderError, match=r"ollama pull qwen3-embedding:0\.6b"),
    ):
        OllamaEmbedder("qwen3-embedding:0.6b", 1024).embed_query("q")


def test_disconnected_server_has_actionable_error() -> None:
    with (
        patch("app.providers._bounded_post", side_effect=httpx.ConnectError("refused")),
        pytest.raises(ProviderError, match="ollama serve"),
    ):
        OllamaEmbedder("qwen3-embedding:0.6b", 1024).embed_query("q")


def test_ollama_is_wired_into_service_without_hosted_credentials(settings: Settings) -> None:
    settings = settings.model_copy(
        update={
            "embedding_provider": "ollama",
            "embedding_model": "qwen3-embedding:0.6b",
            "llm_provider": "ollama",
            "llm_model": "qwen3.6:latest",
        }
    )
    service = Service(settings)
    assert isinstance(service.embedder, OllamaEmbedder)
    assert isinstance(service.llm, OllamaLLM)
    assert isinstance(build_embedder("ollama", "qwen", 2), OllamaEmbedder)
    assert isinstance(build_llm("ollama", "qwen"), OllamaLLM)


def test_ollama_eval_defaults_are_pinned(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RAG_EMBEDDING_MODEL", "openai/text-embedding-3-small")
    settings = eval_settings(Path("corpus"), "ollama", "ollama")
    assert settings.embedding_model == "qwen3-embedding:0.6b"
    assert settings.embedding_dim == 1024
    assert settings.llm_model == "qwen3.6:latest"
    assert settings.ollama_url == "http://127.0.0.1:11434"


def test_local_readiness_checks_model_capabilities(service: Service) -> None:
    service.settings.llm_provider = "ollama"
    service.settings.llm_model = "qwen3.6:latest"
    with patch(
        "app.providers._bounded_post", return_value=response({"capabilities": ["completion"]})
    ) as request:
        assert service.readiness()["status"] == "ready"
    assert request.call_args.args[0].endswith("/api/show")
    with patch(
        "app.providers._bounded_post", return_value=response({"capabilities": ["embedding"]})
    ):
        assert service.readiness()["status"] == "not_ready"


def test_local_models_ingest_retrieve_and_generate_together(settings: Settings) -> None:
    local = settings.model_copy(
        update={
            "embedding_provider": "ollama",
            "embedding_model": "qwen3-embedding:0.6b",
            "llm_provider": "ollama",
            "llm_model": "qwen3.6:latest",
        }
    )
    import json as json_module

    def post(url, *, headers, json, **kwargs):
        assert kwargs["trust_env"] is False
        if url.endswith("/api/embed"):
            return response(
                {"embeddings": [[1.0] + [0.0] * (local.embedding_dim - 1) for _ in json["input"]]}
            )
        assert url.endswith("/api/chat")
        context = json["messages"][1]["content"].split("\n\nQUESTION:", 1)[0]
        first = context.split("[c1] ", 1)[1].split("\n\n[c2] ", 1)[0]
        excerpt = " ".join(first.split("\n", 1)[1].split())[:120].rsplit(" ", 1)[0]
        return response(
            {
                "done": True,
                "done_reason": "stop",
                "prompt_eval_count": 20,
                "eval_count": 10,
                "message": {
                    "content": json_module.dumps(
                        {
                            "found": True,
                            "answer": excerpt + " [c1]",
                            "citations": ["c1"],
                            "confidence": 0.9,
                        }
                    )
                },
            }
        )

    with patch("app.providers._bounded_post", side_effect=post):
        service = Service(local)
        assert service.ingest().chunks_written > 0
        answer, trace = service.ask("What are dbt models?")
    assert answer.found and answer.citations and not answer.parse_error
    assert trace.cost_usd is None
    assert (trace.input_tokens, trace.output_tokens) == (20, 10)


@pytest.mark.parametrize(
    "failure,expected",
    [
        (
            ProviderError("Cannot connect to Ollama at http://private-host:11434"),
            "Cannot reach Ollama",
        ),
        (ProviderError("Ollama returned HTTP 404. Model not found."), "model is not installed"),
        (TimeoutError("private diagnostic"), "within five seconds"),
    ],
)
def test_readiness_explains_local_model_failures_without_raw_details(service, failure, expected):
    service.settings.llm_provider = "ollama"
    with patch("app.service.check_ollama_model", side_effect=failure):
        result = service.readiness()
    assert result["status"] == "not_ready"
    assert expected in result["warning"]
    assert "private-host" not in result["warning"] and "private diagnostic" not in result["warning"]
