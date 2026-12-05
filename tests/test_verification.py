"""Offline contracts for the experimental semantic verifier and policy."""

import json
from unittest.mock import Mock

import pytest
from app.context import build_context
from app.generation.generator import parse_response
from app.generation.verification import (
    MAX_CLAIMS,
    check_claims,
    claims_in,
    trial_policy,
    verify_claims,
)
from app.models import Chunk, ScoredChunk
from app.providers import ProviderError


def _answer(text, passages, variant="grounded"):
    _, lookup = build_context(
        [
            ScoredChunk(Chunk(str(i), content, "doc", "doc.md", "Source", "Scope"), 1)
            for i, content in enumerate(passages)
        ]
    )
    result, error = parse_response(
        json.dumps({"found": True, "answer": text, "citations": []}), lookup, variant
    )
    assert error is None
    return result, lookup


def _decision(index, verdict, scope, required, *evidence):
    return {
        "index": index,
        "verdict": verdict,
        "scope": scope,
        "required": required,
        "evidence": [{"alias": alias, "quote": quote} for alias, quote in evidence],
    }


def _model(*decisions, complete=True):
    llm = Mock()
    llm.complete.return_value = (
        json.dumps({"complete": complete, "decisions": decisions}),
        100,
        25,
    )
    return llm


def test_claim_offsets_for_prose_and_whole_code_and_tables():
    answer = (
        "Le modèle fonctionne. [c1] Ensuite, il écrit. [c1]\n\n"
        "```sql\nselect 1\n\nselect 2\n```\n[c2]\n\n"
        "| key | value |\n| --- | --- | [c1]"
    )
    claims = claims_in(answer)
    assert all(answer[c.start : c.end] == c.text for c in claims)
    assert next(c for c in claims if "```" in c.text).aliases == ("c2",)
    assert next(c for c in claims if "```" in c.text).text.count("select") == 2
    assert len(claims) == 4
    assert len(claims_in(answer, strict=True)) == 3


def test_deterministic_source_scope_and_negation():
    result, lookup = _answer(
        "Use `source:snowplow.event` [c1].",
        ["Use source:snowplow for the whole source or source:snowplow.event for one table."],
    )
    scoped = check_claims(
        "How do I check freshness for just one of my declared sources?", result, lookup
    )
    assert (scoped.findings[0].scope, scoped.findings[0].verdict) == ("mismatch", "insufficient")
    result, lookup = _answer("dbt does not validate syntax [c1].", ["dbt validates syntax."])
    assert (
        check_claims("Does dbt validate syntax?", result, lookup).findings[0].verdict
        == "contradicted"
    )


def test_model_verifies_joint_spans_with_exact_offsets_and_trims_optional_claim():
    result, lookup = _answer(
        "La configuration gagne [c1][c2].\n\nTraditionally it also modifies old data [c2].",
        ["The resource option takes precedence.", "The CLI flag has lower priority."],
    )
    llm = _model(
        _decision(
            0, "supported", "match", True, ("c1", "takes precedence"), ("c2", "lower priority")
        ),
        _decision(1, "insufficient", "match", False),
    )
    review = verify_claims(llm, "Quelle option gagne?", result, lookup)
    assert (review.calls, review.input_tokens, review.output_tokens) == (1, 100, 25)
    assert [lookup[s.alias].chunk.text[s.start : s.end] for s in review.findings[0].evidence] == [
        "takes precedence",
        "lower priority",
    ]
    changed, action = trial_policy(result, lookup, review)
    assert action == "trimmed"
    assert changed.answer == "La configuration gagne [c1][c2]."
    assert [citation.reference_id for citation in changed.citations] == ["c1", "c2"]
    assert "Traditionally" in result.answer


@pytest.mark.parametrize(
    "failure", ["unknown", "invented", "duplicate", "malformed", "timeout", "provider"]
)
def test_invalid_or_failed_verifier_preserves_incumbent(failure):
    result, lookup = _answer(
        "The docs require v2 [c1].", ["The command requires v2.", "v1 archive"]
    )
    good = _decision(0, "supported", "match", True, ("c1", "requires v2"))
    llm = _model(good)
    if failure == "unknown":
        llm = _model(_decision(0, "supported", "match", True, ("c2", "v1 archive")))
    elif failure == "invented":
        llm = _model(_decision(0, "supported", "match", True, ("c1", "requires v3")))
    elif failure == "duplicate":
        llm = _model(good, good)
    elif failure == "malformed":
        llm.complete.return_value = ("nonsense", 1, 1)
    elif failure == "timeout":
        llm.complete.side_effect = TimeoutError
    else:
        llm.complete.side_effect = ProviderError
    review = verify_claims(llm, "Which version?", result, lookup)
    assert review.error and review.calls == 1
    assert trial_policy(result, lookup, review) == (result, "degraded_fallback")


def test_policy_partial_strict_retains_whole_valid_excerpt():
    result, lookup = _answer(
        "One supported rule. [c1]\n\nAnother excerpt. [c2]",
        ["One supported rule.", "Another excerpt."],
        "strict",
    )
    review = verify_claims(
        _model(
            _decision(0, "supported", "match", True, ("c1", "One supported rule.")),
            _decision(1, "insufficient", "mismatch", True),
            complete=False,
        ),
        "Which rules apply?",
        result,
        lookup,
    )
    revised, action = trial_policy(result, lookup, review)
    assert action == "partial"
    assert revised.answer == "One supported rule. [c1]"
    assert revised.status == "answered"


def test_policy_can_abstain_and_overlimit_does_not_call_verifier():
    result, lookup = _answer("Use the private setting [c1].", ["General public configuration."])
    review = verify_claims(
        _model(_decision(0, "insufficient", "mismatch", True), complete=False),
        "Which value did my job use?",
        result,
        lookup,
    )
    revised, action = trial_policy(result, lookup, review)
    assert (revised.status, action) == ("insufficient_context", "abstained")
    large, lookup = _answer(
        "\n\n".join(f"Claim {i} [c1]." for i in range(MAX_CLAIMS + 1)), ["Excerpts."]
    )
    llm = _model()
    over_limit = verify_claims(llm, "What is the scope?", large, lookup)
    llm.complete.assert_not_called()
    assert over_limit.over_limit
