"""Translated answers need attribution, rather than English substring equality."""

import json
from unittest.mock import Mock

import pytest
from app.generation.generator import GROUNDED_SYSTEM, Generator, build_context, parse_response
from app.models import Chunk, ScoredChunk

QUESTION = "How do incremental models work? Answer in russian"
RUSSIAN = "Инкрементальные модели обрабатывают только новые строки после предыдущего запуска."


@pytest.fixture()
def passages():
    return [
        ScoredChunk(
            Chunk(
                "incremental",
                "Incremental models only transform new rows since the last run.",
                "models",
                "models.md",
                "Models",
                "Incremental models",
            ),
            1,
        )
    ]


def response(answer=RUSSIAN + " [c1]", citations=None):
    return json.dumps(
        {"found": True, "answer": answer, "citations": ["c1"] if citations is None else citations},
        ensure_ascii=False,
    )


def test_translation_is_accepted_by_default_but_strict_remains_verbatim(settings, passages):
    llm = Mock()
    llm.complete.return_value = (response(), 10, 20)
    result = Generator(llm, settings).generate(QUESTION, passages)
    assert result.found and result.answer == RUSSIAN + " [c1]"
    assert result.prompt_variant == "grounded"
    assert result.citations[0].chunk_id == "incremental"
    assert llm.complete.call_args.kwargs["system"] == GROUNDED_SYSTEM
    assert QUESTION in llm.complete.call_args.kwargs["user"]
    _, lookup = build_context(passages)
    strict, error = parse_response(response(), lookup, "strict")
    assert not strict.found and error == "citation_unsupported"


@pytest.mark.parametrize(
    "raw,error",
    [
        (response(citations=["c99"]), "citation_unknown"),
        (response(answer=RUSSIAN + " [c99]"), "citation_unknown"),
        (response(answer=RUSSIAN, citations=[]), "citation_missing"),
        (response(answer=RUSSIAN + " [c1]\n\nUnattributed paragraph"), "citation_uncovered"),
        (response(answer="[c1]"), "answer_empty"),
        (RUSSIAN, "unparseable_json"),
    ],
)
def test_grounded_validation_rejects_bad_attribution(passages, raw, error):
    _, lookup = build_context(passages)
    result, actual_error = parse_response(raw, lookup, "grounded")
    assert not result.found and not result.answer and actual_error == error


def test_response_wide_citations_preserve_translated_answer(passages):
    _, lookup = build_context(passages)
    result, error = parse_response(response(answer=RUSSIAN), lookup, "grounded")
    assert error is None and result.found
    assert RUSSIAN in result.answer and "[c1]" in result.answer


def test_grounded_retry_keeps_language_and_counts_both_calls(settings, passages):
    llm = Mock()
    llm.complete.side_effect = [("bad JSON", 10, 2), (response(), 20, 8)]
    result = Generator(llm, settings).generate(QUESTION, passages)
    assert result.found and RUSSIAN in result.answer
    assert (result.usage_input_tokens, result.usage_output_tokens) == (30, 10)
    retry = llm.complete.call_args.kwargs
    assert QUESTION in retry["user"]
    assert "requested" in retry["system"] and "source_ids" not in retry["system"]


def test_grounded_retry_does_not_override_honest_abstention(settings, passages):
    llm = Mock()
    llm.complete.return_value = ('{"found":false,"answer":"","citations":[]}', 10, 2)
    result = Generator(llm, settings).generate(QUESTION, passages)
    assert result.status == "insufficient_context"
    assert llm.complete.call_count == 1
