"""Provider abstractions: embeddings, LLM generation, reranking.

Every external dependency sits behind a Protocol so tests, eval variants and
model comparisons can swap implementations without touching call sites. Each
provider ships a deterministic local fallback that requires no API key.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Sequence
from typing import Any, Protocol, runtime_checkable

import numpy as np

# --------------------------------------------------------------------------
# Embeddings
# --------------------------------------------------------------------------


@runtime_checkable
class Embedder(Protocol):
    dim: int

    def embed_documents(self, texts: Sequence[str]) -> np.ndarray: ...

    def embed_query(self, text: str) -> np.ndarray: ...


_TOKEN_RE = re.compile(r"[a-z0-9]+")


class HashEmbedder:
    """Deterministic bag-of-token-hashes embedder. No API key, fully reproducible.

    Not semantically strong, but it makes the whole pipeline (and the eval
    harness) runnable and testable offline. Swap for a hosted model to get real
    retrieval quality.
    """

    def __init__(self, dim: int = 512) -> None:
        self.dim = dim

    def _vector(self, text: str) -> np.ndarray:
        vec = np.zeros(self.dim, dtype=np.float32)
        tokens = _TOKEN_RE.findall(text.lower())
        for token in tokens:
            digest = hashlib.blake2b(token.encode(), digest_size=8).digest()
            idx = int.from_bytes(digest[:4], "little") % self.dim
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vec[idx] += sign
        norm = float(np.linalg.norm(vec))
        if norm > 0:
            vec /= norm
        return vec

    def embed_documents(self, texts: Sequence[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        return np.vstack([self._vector(t) for t in texts])

    def embed_query(self, text: str) -> np.ndarray:
        return self._vector(text)


class MistralEmbedder:
    """Mistral hosted embeddings (requires MISTRAL_API_KEY).

    `mistral-embed` returns 1024-dimensional vectors. The returned dimension is
    validated against the configured one, because a silent mismatch would
    corrupt the persisted vector index.
    """

    API_URL = "https://api.mistral.ai/v1/embeddings"
    MAX_BATCH = 64

    def __init__(self, model: str = "mistral-embed", dim: int = 1024) -> None:
        self.model = model
        self.dim = dim

    def embed_documents(self, texts: Sequence[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        batches: list[np.ndarray] = []
        for start in range(0, len(texts), self.MAX_BATCH):
            batches.append(self._call(list(texts[start : start + self.MAX_BATCH])))
        return np.vstack(batches)

    def embed_query(self, text: str) -> np.ndarray:
        vector: np.ndarray = self._call([text])[0]
        return vector

    def _call(self, texts: Sequence[str]) -> np.ndarray:
        resp = _post_with_retry(
            self.API_URL,
            headers={"Authorization": f"Bearer {_require_env('MISTRAL_API_KEY')}"},
            json={"input": list(texts), "model": self.model, "encoding_format": "float"},
        )
        rows = sorted(resp.json()["data"], key=lambda d: d["index"])
        if [r["index"] for r in rows] != list(range(len(texts))):
            raise ValueError("invalid embedding response indices")
        vectors = np.asarray([r["embedding"] for r in rows], dtype=np.float32)
        if len(vectors) != len(texts):
            raise RuntimeError(
                f"Mistral returned {len(vectors)} embeddings for {len(texts)} inputs"
            )
        if vectors.ndim != 2 or not np.isfinite(vectors).all():
            raise ValueError("invalid embedding values")
        if vectors.shape[1] != self.dim:
            raise ValueError(
                f"embedding dim mismatch: {self.model} returned {vectors.shape[1]}, "
                f"but RAG_EMBEDDING_DIM is {self.dim}. "
                f"Set RAG_EMBEDDING_DIM={vectors.shape[1]} and re-ingest."
            )
        # L2-normalise so cosine similarity == dot product in the local store
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        return vectors / np.where(norms == 0, 1.0, norms)


class OllamaEmbedder:
    """Local semantic embeddings via Ollama, with strict shape and truncation checks."""

    MAX_BATCH = 16
    QWEN_QUERY_INSTRUCTION = (
        "Instruct: Given a question about dbt, retrieve relevant documentation "
        "passages that answer it.\nQuery:"
    )

    def __init__(self, model: str, dim: int, url: str = "http://127.0.0.1:11434") -> None:
        self.model, self.dim, self.url = model, dim, url.rstrip("/")

    def embed_documents(self, texts: Sequence[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        return np.vstack(
            [
                self._call(list(texts[start : start + self.MAX_BATCH]))
                for start in range(0, len(texts), self.MAX_BATCH)
            ]
        )

    def embed_query(self, text: str) -> np.ndarray:
        if self.model.split(":", 1)[0] == "qwen3-embedding":
            text = self.QWEN_QUERY_INSTRUCTION + text
        vector: np.ndarray = self._call([text])[0]
        return vector

    def _call(self, texts: list[str]) -> np.ndarray:
        data = _ollama_post(
            self.url,
            "/api/embed",
            {
                "model": self.model,
                "input": texts,
                "truncate": False,
                "keep_alive": "5m",
            },
        )
        try:
            vectors = np.asarray(data["embeddings"], dtype=np.float32)
        except (KeyError, TypeError, ValueError) as exc:
            raise ProviderError("Ollama returned an invalid embeddings response") from exc
        if vectors.shape != (len(texts), self.dim) or not np.isfinite(vectors).all():
            raise ProviderError(
                f"Ollama embedding shape {vectors.shape} does not match "
                f"({len(texts)}, {self.dim}), or contains non-finite values. "
                "Check RAG_EMBEDDING_MODEL and RAG_EMBEDDING_DIM, then re-ingest."
            )
        norms = np.linalg.norm(vectors.astype(np.float64), axis=1, keepdims=True)
        if np.any(norms == 0):
            raise ProviderError("Ollama returned a zero embedding")
        normalized: np.ndarray = (vectors / norms).astype(np.float32)
        return normalized


def _ollama_post(url: str, route: str, payload: dict[str, object]) -> dict[str, Any]:
    import httpx

    try:
        response = _bounded_post(url.rstrip("/") + route, headers={}, json=payload, trust_env=False)
    except httpx.TransportError as exc:
        raise ProviderError(f"Cannot connect to Ollama at {url}; start `ollama serve`.") from exc
    if response.status_code >= 400:
        if response.status_code == 404:
            hint = f"Model not found. Run `ollama pull {payload['model']}`."
        elif response.status_code in {400, 413, 422}:
            hint = (
                "Check model capabilities and input size; oversized embeddings are not truncated."
            )
        else:
            hint = "Check the Ollama server logs and available memory."
        raise ProviderError(f"Ollama returned HTTP {response.status_code}. {hint}")
    data = response.json()
    if not isinstance(data, dict) or data.get("error"):
        raise ProviderError("Ollama returned an invalid or failed response")
    return data


def check_ollama_model(url: str, model: str, capability: str) -> bool:
    """Inspect installed model capabilities without loading weights or doing inference."""
    data = _ollama_post(url, "/api/show", {"model": model})
    return capability in data.get("capabilities", [])


def _require_env(name: str) -> str:
    import os

    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"{name} is required for this provider")
    return value


def _bounded_post(
    url: str, headers: dict[str, str], json: dict[str, object], *, trust_env: bool = True
) -> Any:
    """Read provider responses incrementally, checking deadlines and memory limits."""
    import httpx

    from app.locking import remaining_seconds

    timeout = httpx.Timeout(
        remaining_seconds(),
        connect=min(5, remaining_seconds()),
        write=min(5, remaining_seconds()),
        pool=min(1, remaining_seconds()),
    )
    with httpx.stream(
        "POST", url, headers=headers, json=json, timeout=timeout, trust_env=trust_env
    ) as response:
        parts = []
        size = 0
        for part in response.iter_bytes():
            remaining_seconds()
            size += len(part)
            if size > 16 * 1024 * 1024:
                raise ProviderError("provider response exceeds size limit")
            parts.append(part)
        decoded_headers = {
            k: v
            for k, v in response.headers.items()
            if k not in {"content-encoding", "content-length"}
        }
        return httpx.Response(
            response.status_code,
            headers=decoded_headers,
            content=b"".join(parts),
            request=response.request,
        )


def _post_with_retry(url: str, headers: dict[str, str], json: dict[str, object]) -> Any:
    """POST with retries on 429/5xx and transport errors (exponential backoff)."""
    import httpx
    from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

    from app.locking import remaining_seconds

    def _retryable(exc: BaseException) -> bool:
        if isinstance(exc, httpx.HTTPStatusError):
            return exc.response.status_code in {429, 500, 502, 503, 504}
        return isinstance(exc, (httpx.TransportError, httpx.TimeoutException))

    @retry(
        retry=retry_if_exception(_retryable),
        stop=stop_after_attempt(4),
        wait=wait_exponential(multiplier=0.5, max=8),
        reraise=True,
    )
    def _do() -> Any:
        resp = _bounded_post(url, headers=headers, json=json)
        remaining_seconds()
        if resp.status_code >= 400:
            # Retryable statuses must keep bubbling as HTTPStatusError so the
            # retry policy can act on them; only terminal ones become ProviderError.
            if resp.status_code in {429, 500, 502, 503, 504}:
                resp.raise_for_status()
            raise ProviderError(_describe_http_error(resp, url))
        return resp

    return _do()


class ProviderError(RuntimeError):
    """Provider call failed with an actionable, user-facing message."""


def _describe_http_error(resp: Any, url: str) -> str:
    """Turn a provider HTTP error into something a human can act on."""
    try:
        detail = resp.json().get("detail") or resp.json().get("message")
    except Exception:
        detail = resp.text[:300]

    status = resp.status_code
    if status in {401, 403}:
        hint = (
            "MISTRAL_API_KEY is missing, invalid, or expired.\n"
            "  Check the key at https://console.mistral.ai/ and put the current "
            "value in .env as MISTRAL_API_KEY=..."
        )
    elif status == 402:
        hint = "Mistral account has no remaining credit; check plan/billing."
    elif status == 404:
        hint = "Model or endpoint not found; check RAG_EMBEDDING_MODEL / RAG_LLM_MODEL."
    elif status == 422:
        hint = "Mistral rejected the request payload (often a bad model name or input)."
    else:
        hint = "Unexpected provider error."

    return f"{status} from {url}\n  detail: {detail}\n  {hint}"


def build_embedder(
    provider: str, model: str, dim: int, ollama_url: str = "http://127.0.0.1:11434"
) -> Embedder:
    match provider:
        case "hash":
            return HashEmbedder(dim=dim)
        case "mistral":
            return MistralEmbedder(model=model, dim=dim)
        case "ollama":
            return OllamaEmbedder(model, dim, ollama_url)
        case _:
            raise ValueError(f"unknown embedding provider: {provider}")


# --------------------------------------------------------------------------
# Reranker
# --------------------------------------------------------------------------


@runtime_checkable
class Reranker(Protocol):
    def rerank(self, query: str, passages: Sequence[str]) -> list[float]: ...


class LexicalReranker:
    """Offline cross-encoder stand-in: IDF-weighted query-term overlap.

    Cheap and deterministic: it fills the reranker slot so the stage can be
    wired, tested and toggled in the eval without a key. It is not a quality
    gain. In the offline eval it lowers MRR and citation accuracy on top of
    hybrid retrieval (see README), so a real cross-encoder belongs here.
    """

    def rerank(self, query: str, passages: Sequence[str]) -> list[float]:
        if not passages:
            return []
        q_terms = set(_TOKEN_RE.findall(query.lower()))
        if not q_terms:
            return [0.0] * len(passages)

        tokenised = [_TOKEN_RE.findall(p.lower()) for p in passages]
        n = len(tokenised)
        df = {t: sum(1 for doc in tokenised if t in set(doc)) for t in q_terms}
        scores: list[float] = []
        for doc in tokenised:
            doc_set = set(doc)
            matched = q_terms & doc_set
            idf = sum(math.log((n + 1) / (df[t] + 0.5)) for t in matched)
            coverage = len(matched) / len(q_terms)
            length_penalty = 1.0 / (1.0 + len(doc) / 400.0)
            scores.append(idf * coverage * length_penalty)
        return scores


class CohereReranker:
    """Cohere hosted rerank (requires COHERE_API_KEY)."""

    def __init__(self, model: str = "rerank-v3.5") -> None:
        self.model = model

    def rerank(self, query: str, passages: Sequence[str]) -> list[float]:
        import httpx

        resp = httpx.post(
            "https://api.cohere.com/v2/rerank",
            headers={"Authorization": f"Bearer {_require_env('COHERE_API_KEY')}"},
            json={
                "model": self.model,
                "query": query,
                "documents": list(passages),
                "top_n": len(passages),
            },
            timeout=60.0,
        )
        resp.raise_for_status()
        results = sorted(resp.json()["results"], key=lambda r: r["index"])
        return [float(r["relevance_score"]) for r in results]


def build_reranker(provider: str) -> Reranker:
    match provider:
        case "lexical" | "local":
            return LexicalReranker()
        case "cohere":
            return CohereReranker()
        case _:
            raise ValueError(f"unknown reranker provider: {provider}")


# --------------------------------------------------------------------------
# LLM
# --------------------------------------------------------------------------


@runtime_checkable
class LLMClient(Protocol):
    """Returns raw text; structured parsing happens in the generation layer."""

    def complete(self, *, system: str, user: str, max_tokens: int) -> tuple[str, int, int]: ...


class FakeLLM:
    """Deterministic offline LLM used by tests and for key-free smoke runs.

    It does not fabricate answers: given context it echoes a short extractive
    summary and reports `found` based on whether context was supplied. This
    keeps eval plumbing honest while never pretending to be a real model.
    """

    def __init__(self, answer: str | None = None) -> None:
        self._answer = answer

    def complete(self, *, system: str, user: str, max_tokens: int) -> tuple[str, int, int]:
        del max_tokens  # the offline stub ignores the token budget
        if self._answer is not None:
            return self._answer, len(system + user) // 4, len(self._answer) // 4

        context_marker = "CONTEXT:"
        context = user.split(context_marker, 1)[1] if context_marker in user else ""
        context = context.rsplit("\n\nQUESTION:", 1)[0]
        # collect the c1..cN keys the generator put in the prompt
        keys = re.findall(r"^\[(c\d+)\]", context, re.MULTILINE)
        if "source_ids" in system:
            answer = json.dumps({"found": bool(keys), "source_ids": keys[:1]})
            return answer, len(system + user) // 4, len(answer) // 4
        if not keys:
            answer = '{"found": false, "answer": "", "citations": [], "confidence": 0.0}'
            return answer, len(system + user) // 4, len(answer) // 4

        # extractive stand-in: first prose sentence of the top chunk, citing it
        first = re.split(
            r"^\[c\d+\] doc:", context.split("[c1]", 1)[1], maxsplit=1, flags=re.MULTILINE
        )[0]
        lines = [ln for ln in first.splitlines() if ln.strip()]
        # drop the "doc: ... | section: ..." header line the prompt builder adds
        if lines and lines[0].strip().startswith("doc: "):
            lines = lines[1:]
        full_body = " ".join(" ".join(lines).split())
        body = full_body[:300]
        if len(full_body) > 300 and body[-1:].isalnum() and full_body[300].isalnum():
            body = body.rsplit(" ", 1)[0]
        if not body:
            answer = '{"found": false, "answer": "", "citations": [], "confidence": 0.0}'
            return answer, len(system + user) // 4, len(answer) // 4
        payload = {
            "found": True,
            "answer": body + " [" + keys[0] + "]",
            "citations": [keys[0]],
            "confidence": 0.5,
        }
        answer = json.dumps(payload)
        return answer, len(system + user) // 4, len(answer) // 4


class MistralLLM:
    """Mistral chat completions via REST (requires MISTRAL_API_KEY).

    Uses `response_format=json_object` so strict-mode JSON parsing is reliable
    rather than a best-effort retry.
    """

    API_URL = "https://api.mistral.ai/v1/chat/completions"

    def __init__(self, model: str, temperature: float = 0.0) -> None:
        self.model = model
        self.temperature = temperature

    def complete(self, *, system: str, user: str, max_tokens: int) -> tuple[str, int, int]:
        resp = _post_with_retry(
            self.API_URL,
            headers={
                "Authorization": f"Bearer {_require_env('MISTRAL_API_KEY')}",
                "Content-Type": "application/json",
            },
            json={
                "model": self.model,
                "temperature": self.temperature,
                # Mistral rejects greedy decoding (temperature 0) unless top_p is exactly 1,
                # and the model default is not 1
                "top_p": 1.0,
                "max_tokens": max_tokens,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
            },
        )
        data = resp.json()
        choice = data["choices"][0]
        content = _message_text(choice["message"]["content"]).strip()
        usage = data.get("usage") or {}
        if not content and choice.get("finish_reason") == "length":
            # reasoning models (mistral-large-latest is one) spend max_tokens on
            # thinking first; an empty, truncated reply is a config error, not an abstention
            raise ProviderError(
                f"{self.model} hit max_tokens={max_tokens} before producing an answer "
                f"({usage.get('completion_tokens', '?')} completion tokens, mostly reasoning).\n"
                "  Raise RAG_LLM_MAX_TOKENS (4096 is the default)."
            )
        return content, int(usage.get("prompt_tokens", 0)), int(usage.get("completion_tokens", 0))


class OllamaLLM:
    """Local Qwen (or another chat model) with non-streaming JSON responses."""

    def __init__(
        self, model: str, url: str = "http://127.0.0.1:11434", context_budget: int = 12000
    ) -> None:
        self.model, self.url, self.context_budget = model, url, context_budget

    def complete(self, *, system: str, user: str, max_tokens: int) -> tuple[str, int, int]:
        data = _ollama_post(
            self.url,
            "/api/chat",
            {
                "model": self.model,
                "stream": False,
                "format": "json",
                "think": False,
                "keep_alive": "5m",
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "options": {
                    "temperature": 0,
                    "num_predict": max_tokens,
                    "num_ctx": self.context_budget + max_tokens,
                },
            },
        )
        message = data.get("message")
        if (
            data.get("done") is not True
            or not isinstance(message, dict)
            or not isinstance(message.get("content"), str)
        ):
            raise ProviderError("Ollama returned an incomplete chat response")
        if data.get("done_reason") == "length":
            raise ProviderError("Ollama exhausted its output budget; raise RAG_LLM_MAX_TOKENS.")
        return (
            message["content"].strip(),
            int(data.get("prompt_eval_count", 0)),
            int(data.get("eval_count", 0)),
        )


def _message_text(content: Any) -> str:
    """Chat message content as text.

    Mistral returns either a plain string or a list of typed chunks
    (`{"type": "text", "text": ...}`, plus e.g. thinking/reference chunks). Only
    text chunks are the answer; anything else would corrupt the JSON payload.
    """
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    return "".join(
        str(chunk.get("text", ""))
        for chunk in content
        if isinstance(chunk, dict) and chunk.get("type") == "text"
    )


def build_llm(
    provider: str,
    model: str,
    ollama_url: str = "http://127.0.0.1:11434",
    context_budget: int = 12000,
) -> LLMClient:
    match provider:
        case "fake":
            return FakeLLM()
        case "mistral":
            return MistralLLM(model=model)
        case "ollama":
            return OllamaLLM(model, ollama_url, context_budget)
        case _:
            raise ValueError(f"unknown llm provider: {provider}")
