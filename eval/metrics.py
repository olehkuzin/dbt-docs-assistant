"""Shared outcome and metric definitions for new runs and reviewed reports."""

from __future__ import annotations

import math
import statistics
from collections.abc import Sequence

from eval.benchmark import (
    ERRORS,
    Record,
    evidence_sets,
    is_answerable,
    paired_interval,
    rank_metrics,
    read_review,
)


def outcome(answer: Record, answerable: bool, case: Record | None = None) -> str:
    if answer["status"] in ERRORS:
        return "Error"
    if answer["status"] != "answered":
        return "Missed answer" if answerable else "Appropriate abstention"
    if not answerable:
        return "Incorrect"
    review = answer.get("review")
    if review is None:
        return "Needs review"
    typed = read_review(case, answer) if case is not None else None
    if typed is not None:
        required = {claim["id"] for claim in case.get("required_claims", ())} if case else set()
        if not typed.correct or set(typed.required_claims_met) != required:
            return "Incorrect"
        if not typed.claims or any(claim.verdict != "supported" for claim in typed.claims):
            return "Unsupported"
        return "Supported"
    if type(review["correct"]) is not bool or type(review["supported"]) is not bool:
        raise ValueError("review requires boolean correct and supported fields")
    if not review["correct"]:
        return "Incorrect"
    return "Supported" if review["supported"] else "Unsupported"


def _rate(numerator: float, denominator: int) -> Record:
    return {
        "numerator": numerator,
        "denominator": denominator,
        "value": round(numerator / denominator, 6) if denominator else None,
    }


def _trial_metrics(case: Record, reply: Record) -> Record:
    answerable = is_answerable(case)
    status = reply["status"]
    is_abstention = status == "insufficient_context"
    answer = status == "answered"
    review = read_review(case, reply) if answer else None
    outcome_name = outcome(reply, answerable, case)
    eligible = outcome_name != "Needs review"
    claim_count = len(review.claims) if review else 0
    citations = {citation["ref"] for citation in reply.get("citations", ())}
    supporting = (
        {ref for claim in review.claims for ref in claim.supporting_refs} if review else set()
    )
    correct = int(review.correct) if review else int(outcome_name in {"Supported", "Unsupported"})
    complete = len(set(review.required_claims_met)) if review else 0
    required = len(case.get("required_claims", ()))
    supported = sum(claim.verdict == "supported" for claim in review.claims) if review else 0
    contradicted = sum(claim.verdict == "contradicted" for claim in review.claims) if review else 0
    uncertain = sum(claim.verdict == "uncertain" for claim in review.claims) if review else 0
    return {
        "supported_answers": (int(outcome_name == "Supported"), int(answerable)),
        "answer_review_coverage": (int(answer and eligible), int(answer)),
        "correctness": (correct if answerable else 0, int(answerable and eligible)),
        "completeness": (
            complete if answerable else 0,
            required if answerable and (review or not answer) else 0,
        ),
        "faithfulness": (supported, claim_count),
        "unsupported_claims": (claim_count - supported - uncertain, claim_count),
        "contradicted_claims": (contradicted, claim_count),
        "uncertain_claims": (uncertain, claim_count),
        "citation_precision": (len(supporting), len(citations) if review else 0),
        "citation_completeness": (
            sum(bool(claim.supporting_refs) for claim in review.claims) if review else 0,
            claim_count,
        ),
        "abstention_precision": (int(is_abstention and not answerable), int(is_abstention)),
        "abstention_recall": (int(is_abstention and not answerable), int(not answerable)),
        "false_abstention": (int(is_abstention and answerable), int(answerable)),
        "execution_failure": (int(status in ERRORS), 1),
    }


def _per_arm_metrics(cases: Sequence[Record], arm: str, top_k: int) -> Record:
    totals: dict[str, list[float]] = {}
    counts: dict[str, int] = {}
    retrieval: dict[str, list[float]] = {}
    coverage: dict[str, list[bool]] = {"source": [], "parsed": [], "indexed": []}
    calls: dict[str, list[float]] = {}
    times: dict[str, list[float]] = {}
    missing_sets = 0
    fallbacks: dict[str, int] = {}
    for case in cases:
        reply = case["arms"][arm]
        counts[reply["status"]] = counts.get(reply["status"], 0) + 1
        for key, (numerator, denominator) in _trial_metrics(case, reply).items():
            totals.setdefault(key, []).append(numerator)
            totals.setdefault(f"{key}_denominator", []).append(denominator)
        diag = reply["diagnostics"]
        for reason in diag.get("fallbacks") or ():
            fallbacks[reason] = fallbacks.get(reason, 0) + 1
        for key, value in {"trial": reply["latency_ms"], **diag["stage_latency_ms"]}.items():
            if value is not None:
                times.setdefault(key, []).append(value)
        for key, value in {**diag["call_counts"], **reply.get("usage", {})}.items():
            if value is not None:
                calls.setdefault(key, []).append(value)
        alternatives = evidence_sets(case, reply["evidence"])
        for span in reply["evidence"]:
            for key, values in coverage.items():
                values.append(bool(span[key]))
        if not alternatives:
            continue
        indexed = [group for group in alternatives if all(span["indexed"] for span in group)]
        if not indexed:
            missing_sets += 1
            continue
        for stage, ranks in reply["stage_ids"].items():
            for k in (5, 20):
                if stage in {"ranked", "packed", "cited"} and k > top_k:
                    continue
                for metric, value in rank_metrics(indexed, ranks[:k]).items():
                    if value is not None:
                        retrieval.setdefault(f"{stage}_{metric}@{k}", []).append(value)
    return {
        "counts": counts,
        "scorer_fallbacks": fallbacks,
        "answer": {
            key: _rate(sum(values), int(sum(totals[f"{key}_denominator"])))
            for key, values in totals.items()
            if not key.endswith("_denominator")
        },
        "coverage": {key: _rate(sum(values), len(values)) for key, values in coverage.items()},
        "questions_without_complete_indexed_set": missing_sets,
        "retrieval": {key: _rate(sum(values), len(values)) for key, values in retrieval.items()},
        "latency_ms": {
            key: {
                "n": len(values),
                "p50": statistics.median(values),
                "p95": sorted(values)[math.ceil(len(values) * 0.95) - 1],
                "slowest": sorted(values, reverse=True)[:3] if len(values) < 20 else None,
            }
            for key, values in times.items()
        },
        "usage": {key: {"total": sum(values), "n": len(values)} for key, values in calls.items()},
    }


def summarize(report: Record) -> Record:
    cases = report["questions"]
    arms = list(report["configs"])
    baseline = report["serving_arm"]
    slices = {
        tag: [case for case in cases if tag in case.get("tags", ())]
        for tag in sorted({tag for case in cases for tag in case.get("tags", ())})
    }
    paired = {}
    total_answerable = sum(is_answerable(case) for case in cases)
    for arm in arms:
        if arm == baseline:
            continue
        groups: dict[str, list[float]] = {}
        for case in cases:
            if not is_answerable(case):
                continue
            base_result = outcome(case["arms"][baseline], True, case)
            candidate = outcome(case["arms"][arm], True, case)
            if "Needs review" in (base_result, candidate):
                continue
            delta = float(candidate == "Supported") - float(base_result == "Supported")
            groups.setdefault(case.get("group_id", case["id"]), []).append(delta)
        n = sum(map(len, groups.values()))
        paired[arm] = {
            "baseline": baseline,
            "n": n,
            "groups": len(groups),
            "delta": sum(map(sum, groups.values())) / n if n else None,
            "eligible_answerable": total_answerable,
            "group_bootstrap_95": paired_interval(groups) if n == total_answerable else None,
        }
    return {
        "overall": {
            arm: _per_arm_metrics(cases, arm, report["configs"][arm]["top_k"]) for arm in arms
        },
        "slices": {
            tag: {arm: _per_arm_metrics(rows, arm, report["configs"][arm]["top_k"]) for arm in arms}
            for tag, rows in slices.items()
        },
        "paired_supported_answers": paired,
    }
