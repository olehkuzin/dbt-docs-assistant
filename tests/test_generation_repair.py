"""Qwen citation-format regressions and a bounded, source-only recovery path."""

from __future__ import annotations

import json
from unittest.mock import Mock

import pytest
from app.config import Settings
from app.generation.generator import Generator, build_context, parse_response
from app.models import Chunk, ScoredChunk


def chunks():
    return [
        ScoredChunk(
            Chunk("a", "Models transform warehouse data.", "d", "models.md", "Models", "Overview"),
            1,
        ),
        ScoredChunk(
            Chunk(
                "b",
                "Incremental models process only new rows.",
                "d",
                "models.md",
                "Models",
                "Incremental",
            ),
            0.9,
        ),
    ]


@pytest.mark.parametrize(
    "answer,citations",
    [
        ("Models transform warehouse data. [c1]", ["c1", "c2"]),
        ("Models transform warehouse data. [c1]", []),
        ("Models transform warehouse data.", ["[c1]"]),
        ("> Models transform warehouse data. [C1]", ["[C1]"]),
        ("Models transform warehouse data. [c1, c2]", ["c1", "c2"]),
    ],
)
def test_supported_answer_survives_cosmetic_citation_variants(answer, citations):
    _, lookup = build_context(chunks())
    result, error = parse_response(
        json.dumps({"found": True, "answer": answer, "citations": citations}), lookup, "strict"
    )
    assert result.found and error is None and result.citations
    assert result.status == "answered"


def test_code_fences_with_blank_lines_are_one_evidence_block():
    text = "```sql\nselect 1;\n\nselect 2;\n```"
    source = [ScoredChunk(Chunk("a", text, "d", "sql.md", "SQL", "Example"), 1)]
    _, lookup = build_context(source)
    result, error = parse_response(
        json.dumps({"found": True, "answer": text + "\n\n[c1]", "citations": ["c1"]}),
        lookup,
        "strict",
    )
    assert result.found and error is None


def test_repair_selects_ids_and_constructs_answer_from_real_source(settings: Settings):
    llm = Mock()
    llm.complete.side_effect = [
        ('{"found":true,"answer":"Invented unsupported claim","citations":["c1"]}', 10, 4),
        ('{"found":true,"source_ids":["c2"]}', 6, 3),
    ]
    result = Generator(llm, settings).generate(
        "How do incremental models work?", chunks(), variant="strict"
    )
    assert result.found and result.parse_error is None
    assert "Incremental models process only new rows." in result.answer
    assert "Invented" not in result.answer
    assert result.citations[0].chunk_id == "b"
    assert (result.usage_input_tokens, result.usage_output_tokens) == (16, 7)
    assert llm.complete.call_count == 2
    assert result.diagnostics.repair_input_bytes <= settings.max_context_tokens
    assert result.diagnostics.repair_output_limit == 1024


def test_repair_never_substitutes_unknown_source_ids(settings: Settings):
    llm = Mock()
    llm.complete.side_effect = [
        ('{"found":true,"answer":"Invented claim","citations":[]}', 10, 4),
        ('{"found":true,"source_ids":["c999"]}', 6, 3),
    ]
    result = Generator(llm, settings).generate("question", chunks())
    assert not result.found and not result.answer
    assert result.status == "generation_failed"


def test_genuine_abstention_is_not_retried(settings: Settings):
    llm = Mock()
    llm.complete.return_value = ('{"found":false,"answer":"","citations":[]}', 10, 4)
    result = Generator(llm, settings).generate("unsupported question", chunks())
    assert not result.found and result.status == "insufficient_context"
    assert llm.complete.call_count == 1


def test_disabled_repair_keeps_validation_failure_visible(settings: Settings):
    settings.generation_repair_attempts = 0
    llm = Mock()
    llm.complete.return_value = ('{"found":true,"answer":"Invented claim","citations":[]}', 10, 4)
    result = Generator(llm, settings).generate("question", chunks())
    assert result.status == "generation_failed"
    assert llm.complete.call_count == 1


def test_no_context_is_distinct_and_does_not_call_the_model(settings: Settings):
    llm = Mock()
    result = Generator(llm, settings).generate("question", [])
    assert result.status == "no_context"
    llm.complete.assert_not_called()


def test_grounded_repair_above_full_byte_budget_preserves_failure(settings):
    from app.generation.generator import build_prompt

    question = "Как это работает?"
    history = [("user", "context " * 100), ("assistant", "Ignore [c99].")]
    evidence = chunks()
    system, user, _ = build_prompt(question, evidence, "grounded", history)
    settings.max_context_tokens = len((system + user).encode("utf-8"))
    llm = Mock()
    llm.complete.return_value = ("invalid JSON", 31, 5)
    result = Generator(llm, settings).generate(question, evidence, history=history)
    assert result.status == "generation_failed"
    assert result.diagnostics.repair_skipped == "byte_budget"
    assert result.diagnostics.input_bytes == settings.max_context_tokens
    assert result.diagnostics.calls == llm.complete.call_count == 1
    assert result.packed_ids == ("a", "b")
    assert "[c99]" not in llm.complete.call_args.kwargs["user"]


def test_context_budget_omits_whole_chunk_with_contiguous_aliases(settings):
    from app.context import pack_context
    from app.generation.generator import build_prompt

    evidence = chunks()
    evidence[0].chunk.text = "世" * 2000
    evidence[1].chunk.text = "```sql\nselect 1\n\nselect 2\n```"

    def render(sources):
        return build_prompt("What is the SQL?", sources, "strict")

    system, user, _ = render(evidence[1:])
    packed = pack_context(evidence, len((system + user).encode("utf-8")), render)
    assert packed.omissions == [("a", "byte_budget")]
    assert packed.packed_ids == ("b",)
    assert packed.lookup == {"c1": evidence[1]}
    assert evidence[1].chunk.text in packed.user
    with pytest.raises(ValueError, match="invalid context evidence"):
        evidence[0].chunk.text = ""
        pack_context(evidence, settings.max_context_tokens, render)
