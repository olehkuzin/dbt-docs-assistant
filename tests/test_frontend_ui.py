"""Actual Streamlit interaction tests; install requirements-ui.txt to run these."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

pytest.importorskip("streamlit")
from app.frontend.client import Answer, APIError, Citation, Passage, Status
from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "app/frontend/streamlit_app.py"


def answer(found=True):
    return Answer(
        "Models transform data. [c1]" if found else "",
        found,
        [Citation("Models", "SQL", "models.md", "abc")] if found else [],
        [Passage(1, "Models", "SQL")],
        1500,
    )


def button(app, label):
    return next(b for b in app.button if b.label == label)


def submit(app, question="How do models work?"):
    app.text_area(key="question").input(question)
    return button(app, "Find an answer").click().run(timeout=20)


def test_ui_can_answer_inspect_sources_and_rerun_without_repeating_question(monkeypatch):
    monkeypatch.setenv("RAG_API_KEY", "ui-test-token")
    with (
        patch("app.frontend.client.RAGClient.status", return_value=Status("ready", 120)),
        patch("app.frontend.client.RAGClient.ask", return_value=answer()) as ask,
        patch(
            "app.frontend.client.RAGClient.source", return_value="Original source passage"
        ) as source,
    ):
        app = AppTest.from_file(str(APP)).run(timeout=20)
        assert not app.exception
        submit(app)
        assert not app.exception and ask.call_count == 1
        assert any("Models transform data." in m.value for m in app.markdown)
        button(app, "Read passage").click().run(timeout=20)
        assert not app.exception and source.call_count == 1
        assert any("Original source passage" in m.value for m in app.markdown)
        app.run(timeout=20)
        assert ask.call_count == 1 and source.call_count == 1


def test_ui_explains_authentication_failure(monkeypatch):
    monkeypatch.setenv("RAG_API_KEY", "ui-test-token")
    with (
        patch("app.frontend.client.RAGClient.status", return_value=Status("ready", 120)),
        patch("app.frontend.client.RAGClient.ask", side_effect=APIError("Check the API key.")),
    ):
        app = AppTest.from_file(str(APP)).run(timeout=20)
        submit(app)
        assert not app.exception
        assert app.error[0].value == "Check the API key."
        assert app.session_state["history"] == []


def test_ui_handles_abstention_and_missing_backend(monkeypatch):
    monkeypatch.setenv("RAG_API_KEY", "ui-test-token")
    with (
        patch("app.frontend.client.RAGClient.status", side_effect=APIError("offline")),
        patch("app.frontend.client.RAGClient.ask", return_value=answer(False)),
    ):
        app = AppTest.from_file(str(APP)).run(timeout=20)
        assert any("not connected" in item.value for item in app.warning)
        submit(app)
        assert not app.exception
        assert any("did not contain enough" in item.value for item in app.info)


def test_ui_history_is_reviewable_and_clearable(monkeypatch):
    monkeypatch.setenv("RAG_API_KEY", "ui-test-token")
    with (
        patch("app.frontend.client.RAGClient.status", return_value=Status("ready", 120)),
        patch("app.frontend.client.RAGClient.ask", return_value=answer()) as ask,
    ):
        app = AppTest.from_file(str(APP)).run(timeout=20)
        submit(app, "First question")
        submit(app, "Second question")
        assert not app.exception
        app.selectbox(key="history_choice").select(app.session_state["history"][0]["id"]).run(
            timeout=20
        )
        assert not app.exception and ask.call_count == 2
        assert any("First question" in c.value for c in app.caption)
        button(app, "Clear history").click().run(timeout=20)
        assert not app.exception and app.session_state["history"] == []


def test_ui_validation_failure_does_not_claim_the_documents_are_missing(monkeypatch):
    monkeypatch.setenv("RAG_API_KEY", "ui-test-token")
    failed = answer(False)
    failed.answer_status = "generation_failed"
    failed.validation_error = "citation_missing"
    failed.retrieved[0].chunk_id = "abc"
    with (
        patch("app.frontend.client.RAGClient.status", return_value=Status("ready", 120)),
        patch("app.frontend.client.RAGClient.ask", return_value=failed),
        patch("app.frontend.client.RAGClient.source", return_value="Retrieved supporting passage"),
    ):
        app = AppTest.from_file(str(APP)).run(timeout=20)
        submit(app)
        assert not app.exception
        assert any("could not be validated" in w.value for w in app.warning)
        assert not any("did not contain enough" in item.value for item in app.info)
        button(app, "Read retrieved passage").click().run(timeout=20)
        assert any("Retrieved supporting passage" in m.value for m in app.markdown)
