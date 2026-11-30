"""Small authenticated client; credentials stay out of URLs and error messages."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any
from urllib.parse import quote, urlsplit

import httpx


class APIError(RuntimeError):
    """An actionable message safe to display in the browser."""


def _string(data: dict[str, Any], key: str) -> str:
    value = data.get(key)
    if not isinstance(value, str):
        raise APIError("The service returned an invalid response.")
    return value


@dataclass
class Citation:
    doc: str
    section: str
    doc_path: str
    chunk_id: str


@dataclass
class Passage:
    rank: int
    doc: str
    section: str
    chunk_id: str = ""


@dataclass
class Answer:
    answer: str
    found: bool
    citations: list[Citation]
    retrieved: list[Passage]
    latency_ms: float
    answer_status: str = ""
    validation_error: str | None = None

    @classmethod
    def from_payload(cls, data: dict[str, Any]) -> Answer:
        if type(data.get("found")) is not bool:
            raise APIError("The service returned an invalid response.")
        try:
            citations = [
                Citation(*(_string(row, k) for k in ("doc", "section", "doc_path", "chunk_id")))
                for row in data["citations"]
            ]
            passages = [
                Passage(
                    int(row["rank"]),
                    _string(row, "doc"),
                    _string(row, "section"),
                    str(row.get("chunk_id", "")),
                )
                for row in data["retrieved"]
            ]
            latency = float(data["latency_ms"])
            if not math.isfinite(latency) or latency < 0:
                raise ValueError("invalid latency")
            status = data.get("answer_status") or (
                "answered" if data["found"] else "insufficient_context"
            )
            if status not in {
                "answered",
                "insufficient_context",
                "generation_failed",
                "no_context",
            }:
                raise ValueError("invalid answer status")
            error = data.get("validation_error")
            return cls(
                _string(data, "answer"),
                data["found"],
                citations,
                passages,
                latency,
                str(status),
                str(error) if error else None,
            )
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            raise APIError("The service returned an invalid response.") from exc

    def to_payload(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Status:
    status: str
    chunks: int


class RAGClient:
    def __init__(self, url: str, token: str, transport: httpx.BaseTransport | None = None) -> None:
        parsed = urlsplit(url)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
        ):
            raise APIError("Enter an HTTP service address without credentials or query parameters.")
        self.url, self.token, self.transport = url.rstrip("/"), token.strip(), transport

    def _request(
        self,
        method: str,
        path: str,
        payload: dict[str, object] | None = None,
        *,
        timeout: float = 100,
        allow_unready: bool = False,
    ) -> dict[str, Any]:
        try:
            with httpx.Client(
                base_url=self.url,
                headers={"Authorization": "Bearer " + self.token},
                timeout=timeout,
                trust_env=False,
                transport=self.transport,
            ) as client:
                response = client.request(method, path, json=payload)
        except httpx.TimeoutException as exc:
            raise APIError("The model took too long. Wait a moment before asking again.") from exc
        except httpx.TransportError as exc:
            raise APIError(
                "The service is unavailable. Start it with make run-local, then refresh."
            ) from exc
        if not (response.is_success or (allow_unready and response.status_code == 503)):
            messages = {
                401: "The API key does not match the service. Check Connection settings.",
                403: "This action is not available with the current credentials.",
                404: "This source has changed. Ask the question again.",
                422: "Check your question and search settings, then try again.",
                429: "The service is busy. Wait a moment before asking again.",
                502: "The model could not answer. Check Ollama and its installed models.",
                503: "The index or model is not ready. Run make run-local and refresh.",
                504: "The model took too long. Wait a moment before asking again.",
            }
            raise APIError(
                messages.get(
                    response.status_code,
                    "The service could not complete the request. Check its terminal.",
                )
            )
        try:
            data = response.json()
            if not isinstance(data, dict):
                raise ValueError("expected an object")
            return data
        except ValueError as exc:
            raise APIError(
                "The service returned an unexpected response. Check the service address."
            ) from exc

    def status(self) -> Status:
        data = self._request("GET", "/ready", timeout=3, allow_unready=True)
        if type(data.get("chunks")) is not int:
            raise APIError("The service returned an invalid status response.")
        return Status(_string(data, "status"), data["chunks"])

    def ask(self, question: str, top_k: int) -> Answer:
        if not question.strip() or len(question.strip()) > 2000:
            raise APIError("Enter a question between 1 and 2,000 characters.")
        if not 1 <= top_k <= 20:
            raise APIError("Choose between 1 and 20 passages.")
        return Answer.from_payload(
            self._request("POST", "/ask", {"question": question.strip(), "top_k": top_k})
        )

    def source(self, chunk_id: str) -> str:
        data = self._request("GET", "/sources/" + quote(chunk_id, safe=""), timeout=5)
        return _string(data, "text")


def export_answer(question: str, answer: Answer) -> str:
    lines = ["# " + question, "", answer.answer if answer.found else "No supported answer found."]
    if answer.citations:
        lines += ["", "## Sources", ""]
        lines += [f"- {c.doc} > {c.section} ({c.doc_path})" for c in answer.citations]
    return "\n".join(lines) + "\n"
