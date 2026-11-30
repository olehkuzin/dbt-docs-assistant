"""Streamlit workbench. Run with make ui, or launch the full stack with make run-local."""

from __future__ import annotations

import os
import uuid
from typing import Any

import streamlit as st
from dotenv import dotenv_values

from app.frontend.client import Answer, APIError, RAGClient, export_answer

EXAMPLES = (
    "How do incremental models work?",
    "When should I use ref()?",
    "How do I add data tests?",
)


def set_question(question: str) -> None:
    st.session_state["question"] = question


def render_answer(entry: dict[str, Any], client: RAGClient, position: int) -> None:
    answer = Answer.from_payload(entry["response"])
    identity = entry.get("id", str(position))
    with st.container(border=True):
        st.subheader("Answer")
        if answer.found:
            st.markdown(answer.answer)
            st.caption(
                f"Answered in {answer.latency_ms / 1000:.1f} seconds "
                f"using {len(answer.citations)} source passages."
            )
        elif answer.answer_status == "generation_failed":
            st.warning(
                "The model response could not be validated. Try again or inspect the "
                "retrieved passages in Search details."
            )
        elif answer.answer_status == "no_context":
            st.info("No source passages were available. Check the index or try another question.")
        else:
            st.info(
                "The retrieved passages did not contain enough information to answer this question."
            )
        if answer.citations:
            st.subheader("Sources")
            st.caption("Open the original passage to check the answer.")
            for i, citation in enumerate(answer.citations):
                with st.expander(citation.doc + " — " + citation.section):
                    st.caption(citation.doc_path)
                    source_key = f"source_{identity}_{citation.chunk_id}"
                    if st.button("Read passage", key=f"read_{identity}_{i}"):
                        try:
                            st.session_state[source_key] = client.source(citation.chunk_id)
                        except APIError as exc:
                            st.warning(
                                str(exc)
                                if isinstance(exc, APIError)
                                else "The source response was invalid."
                            )
                    if source_key in st.session_state:
                        st.markdown(st.session_state[source_key])
        st.download_button(
            "Download answer",
            export_answer(entry["question"], answer),
            file_name="dbt-answer.md",
            mime="text/markdown",
            key=f"download_{identity}",
        )
        with st.expander("Search details"):
            st.caption("Passages considered when answering your question.")
            if answer.validation_error:
                st.caption("Model response check: " + answer.validation_error)
            for item in answer.retrieved:
                st.write(f"{item.rank}. {item.doc} — {item.section}")
                if item.chunk_id:
                    source_key = f"source_{identity}_{item.chunk_id}"
                    if st.button("Read retrieved passage", key=f"retrieved_{identity}_{item.rank}"):
                        try:
                            st.session_state[source_key] = client.source(item.chunk_id)
                        except APIError as exc:
                            st.warning(str(exc))
                    if source_key in st.session_state:
                        st.markdown(st.session_state[source_key])


def main() -> None:
    st.set_page_config(page_title="dbt docs desk", page_icon="📖", layout="centered")
    st.markdown(
        """<style>
        .block-container {max-width: 960px; padding-top: 2.5rem; padding-bottom: 3rem;}
        h1 {letter-spacing: -0.045em; font-weight: 700;}
        [data-testid="stSidebar"] {background: #f3f6fa;}
        [data-testid="stForm"] {border-color: #dbe4f0;}
        button:focus-visible, textarea:focus-visible {outline: 3px solid #2563eb;}
        @media (max-width: 640px) {.block-container {padding-top: 1.25rem;}}
        </style>""",
        unsafe_allow_html=True,
    )
    defaults = dotenv_values(".env")
    st.session_state.setdefault("service_url", os.getenv("RAG_API_URL", "http://127.0.0.1:8000"))
    st.session_state.setdefault(
        "api_token",
        os.getenv("RAG_API_KEY") or defaults.get("RAG_API_KEY") or "local-query-key-1234567890",
    )
    st.session_state.setdefault("history", [])
    st.session_state.setdefault("question", "")
    with st.sidebar:
        st.title("dbt docs desk")
        st.caption("Your documentation workspace")
        with st.expander("Connection settings"), st.form("connection"):
            url = st.text_input("Service address", value=st.session_state.service_url)
            token = st.text_input("API key", value=st.session_state.api_token, type="password")
            if st.form_submit_button("Connect"):
                try:
                    RAGClient(url, token)
                    st.session_state.service_url = url
                    st.session_state.api_token = token
                except APIError as exc:
                    st.error(str(exc))
        try:
            client = RAGClient(st.session_state.service_url, st.session_state.api_token)
        except APIError as exc:
            st.error(str(exc))
            st.stop()
        try:
            status = client.status()
            if status.status == "ready":
                st.success("Ready to answer")
            else:
                st.warning("Models or index are not ready")
                st.caption("Check the terminal running make run-local.")
            st.metric("Indexed passages", f"{status.chunks:,}")
        except APIError:
            st.warning("Service not connected")
            st.caption("Start make run-local, then refresh the connection.")
        st.button("Refresh connection")
        st.divider()
        top_k = st.slider("Passages to search", min_value=1, max_value=20, value=5)
        st.caption("Each question is answered independently.")
        if st.button("Clear history"):
            st.session_state.history = []
            for key in list(st.session_state):
                if isinstance(key, str) and key.startswith("source_"):
                    del st.session_state[key]
    st.title("Ask your dbt docs")
    st.write("Find an answer in your documentation, then inspect the sources.")
    if not st.session_state.history:
        st.caption("Try a question")
        for question in EXAMPLES:
            st.button(question, on_click=set_question, args=(question,))
    with st.form("ask", border=True):
        question = st.text_area(
            "Your question",
            key="question",
            height=110,
            max_chars=2000,
            placeholder="For example: How can I test an incremental model?",
        )
        submitted = st.form_submit_button("Find an answer", type="primary")
    if submitted:
        try:
            with st.spinner("Searching your documents and reading the relevant passages…"):
                answer = client.ask(question, top_k)
            entry = {
                "id": uuid.uuid4().hex,
                "question": question.strip(),
                "response": answer.to_payload(),
            }
            st.session_state.history = ([*st.session_state.history, entry])[-10:]
            st.session_state.history_choice = entry["id"]
            active_ids = {item["id"] for item in st.session_state.history}
            for key in list(st.session_state):
                if (
                    isinstance(key, str)
                    and key.startswith("source_")
                    and key.split("_", 2)[1] not in active_ids
                ):
                    del st.session_state[key]
        except APIError as exc:
            st.error(str(exc))
    history = st.session_state.history
    if history:
        choices = [entry["id"] for entry in reversed(history)]
        by_id = {entry["id"]: entry for entry in history}
        if st.session_state.get("history_choice") not in choices:
            st.session_state.history_choice = choices[0]
        if len(history) > 1:
            st.selectbox(
                "Recent questions",
                choices,
                format_func=lambda key: by_id[key]["question"],
                key="history_choice",
            )
        entry = by_id[st.session_state.history_choice]
        st.caption("Question: " + entry["question"])
        render_answer(entry, client, choices.index(entry["id"]))
    else:
        st.caption(
            "Answers and source passages will appear here. Your session keeps up to 10 questions."
        )


if __name__ == "__main__":
    main()
