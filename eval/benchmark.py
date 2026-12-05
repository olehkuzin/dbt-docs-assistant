"""Versioned passage labels and review metrics for the paired comparison."""

from __future__ import annotations

import hashlib
import json
import math
import random
import re
from collections import defaultdict
from collections.abc import Collection, Sequence
from pathlib import Path, PurePosixPath
from typing import Any, Literal, Self

from app.ingestion.chunker import _split_sections
from app.ingestion.parser import IncludeOutcome, parse_file
from app.models import Chunk, ParsedDocument
from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator

Record = dict[str, Any]
STAGES = ("bm25", "dense", "candidates", "rerank_input", "ranked", "packed", "cited")
ERRORS = {"error", "generation_failed"}
REVISION = r"^[0-9a-f]{40}$"


def normalized(text: str) -> str:
    return " ".join(text.split())


def stable_digest(value: Any) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode()).hexdigest()


def validate_relative_path(path: str) -> None:
    relative = PurePosixPath(path)
    if not relative.parts or relative.is_absolute() or ".." in relative.parts or "\\" in path:
        raise ValueError("evidence path outside corpus")
    if relative.as_posix() != path or relative.suffix not in {".md", ".mdx"}:
        raise ValueError("evidence requires a canonical Markdown path")


def confined(corpus: Path, name: str) -> Path:
    validate_relative_path(name)
    path = corpus / name
    if not path.resolve().is_relative_to(corpus.resolve()):
        raise ValueError("evidence path outside corpus")
    return path


class Annotation(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class EvidenceSpan(Annotation):
    id: str = Field(pattern=r"^[a-zA-Z0-9_-]+$")
    path: str
    quote: str = Field(min_length=1)
    revision: str = Field(pattern=REVISION)
    heading: list[str] | None = None
    char_start: int | None = Field(default=None, ge=0)
    char_end: int | None = Field(default=None, gt=0)
    snippet_path: str | None = None
    relevance: Literal[1, 2, 3] | None = None
    claim_ids: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def check_provenance(self) -> Self:
        validate_relative_path(self.path)
        if self.snippet_path is not None:
            validate_relative_path(self.snippet_path)
            if not self.snippet_path.startswith(".snippets/"):
                raise ValueError("snippet path must start with .snippets/")
        start, end = self.char_start, self.char_end
        if (start is None) != (end is None) or (
            start is not None and end is not None and end <= start
        ):
            raise ValueError("invalid cleaned span offsets")
        return self


class GoldClaim(Annotation):
    id: str = Field(pattern=r"^[a-zA-Z0-9_-]+$")
    text: str = Field(min_length=1)


class Scope(Annotation):
    dbt_version: str | None = None
    adapter: str | None = None
    project_scope: str | None = None


class LabelReview(Annotation):
    status: Literal["draft", "approved"]
    author: str = Field(min_length=1)
    reviewer: str | None = Field(default=None, min_length=1)
    adjudication: str | None = None

    @model_validator(mode="after")
    def independent_approval(self) -> Self:
        if self.status == "approved" and (
            self.reviewer is None or self.reviewer.casefold() == self.author.casefold()
        ):
            raise ValueError("approval requires a reviewer independent of the author")
        return self


class BenchmarkCase(Annotation):
    schema_version: Literal[1]
    id: str = Field(pattern=r"^[a-zA-Z0-9_-]+$")
    group_id: str = Field(pattern=r"^[a-zA-Z0-9_-]+$")
    split: Literal["dev", "validation", "test"]
    question: str = Field(min_length=1, max_length=2000)
    tags: list[str] = Field(min_length=1)
    language: str = Field(pattern=r"^[a-z]{2,3}(-[a-zA-Z0-9]{2,8})*$")
    answerability: Literal["answerable", "unanswerable"]
    unanswerable_reason: str | None = Field(default=None, min_length=1)
    scope: Scope = Field(default_factory=Scope)
    required_claims: list[GoldClaim]
    forbidden_claims: list[str] = Field(default_factory=list)
    evidence: list[EvidenceSpan]
    evidence_sets: list[list[str]]
    label_review: LabelReview

    @model_validator(mode="after")
    def check_evidence_sets(self) -> Self:
        if self.answerability == "unanswerable":
            if self.required_claims or self.evidence or self.evidence_sets:
                raise ValueError("unanswerable labels cannot require evidence or answer claims")
            if not self.unanswerable_reason:
                raise ValueError("unanswerable labels need a reason")
            return self

        claims = {claim.id for claim in self.required_claims}
        spans = {span.id: set(span.claim_ids) for span in self.evidence}
        if (
            not claims
            or len(claims) != len(self.required_claims)
            or len(spans) != len(self.evidence)
            or not self.evidence_sets
            or self.unanswerable_reason
        ):
            raise ValueError("invalid answerable rubric or duplicate IDs")
        if any(not ids <= claims for ids in spans.values()):
            raise ValueError("evidence references an unknown claim")
        for group in self.evidence_sets:
            if not group or len(set(group)) != len(group) or not set(group) <= spans.keys():
                raise ValueError("invalid evidence set")
            if set().union(*(spans[span_id] for span_id in group)) != claims:
                raise ValueError("every alternative must cover all required claims")
        if set().union(*map(set, self.evidence_sets)) != spans.keys():
            raise ValueError("each labeled span must belong to an evidence set")
        return self


def load_cases(path: Path, *, require_reviewed: bool = False) -> list[Record]:
    rows: list[Record] = []
    ids: set[str] = set()
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
            if not isinstance(row, dict):
                raise ValueError("expected an object")
            if "schema_version" in row:
                case = BenchmarkCase.model_validate(row)
                if require_reviewed and case.label_review.status != "approved":
                    raise ValueError("label has not been independently approved")
                row = case.model_dump(mode="json", exclude_none=True)
            elif require_reviewed:
                raise ValueError("independent review requires versioned labels")
            else:
                if not all(
                    isinstance(row.get(key), str) and row[key].strip() for key in ("id", "question")
                ) or not isinstance(row.get("evidence"), list):
                    raise ValueError("expected legacy id, question and evidence list")
                for span in row["evidence"]:
                    if not isinstance(span.get("quote"), str) or not normalized(span["quote"]):
                        raise ValueError("empty evidence label")
                    validate_relative_path(span["path"])
            if row["id"] in ids:
                raise ValueError(f"duplicate question ID {row['id']}")
            ids.add(row["id"])
            rows.append(row)
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise ValueError(f"{path.name}:{number}: {exc}") from exc
    if not rows:
        raise ValueError("comparison requires unique labeled questions")
    return rows


def is_answerable(case: Record) -> bool:
    if "answerability" in case:
        return bool(case["answerability"] == "answerable")
    return bool(case.get("answerable", case["evidence"]))


def rubric_digest(cases: Sequence[Record]) -> str:
    keys = (
        "id",
        "answerability",
        "answerable",
        "unanswerable_reason",
        "scope",
        "required_claims",
        "forbidden_claims",
        "rubric",
        "reference_answer",
        "evidence",
        "evidence_sets",
    )
    return stable_digest([{key: row[key] for key in keys if key in row} for row in cases])


def evidence_sets(case: Record, mapped: Sequence[Record]) -> list[list[Record]]:
    if "evidence_sets" not in case:
        return [list(mapped)] if mapped else []
    by_id = {span["id"]: span for span in mapped}
    return [[by_id[span_id] for span_id in group] for group in case["evidence_sets"]]


def corpus_revision(corpus: Path) -> str | None:
    source = corpus / ".source.json"
    if not source.exists():
        return None
    metadata = json.loads(source.read_text(encoding="utf-8"))
    revision = metadata.get("revision") if isinstance(metadata, dict) else None
    return revision if isinstance(revision, str) else None


def _span_origin(
    page: str, includes: Sequence[IncludeOutcome], start: int, end: int
) -> tuple[str | None, list[IncludeOutcome]]:
    overlapping = [
        include
        for include in includes
        if include.start is not None
        and include.end is not None
        and max(start, include.start) < min(end, include.end)
    ]
    deepest = max(overlapping, key=lambda include: len(include.ancestry), default=None)
    if deepest is None:
        return page, overlapping
    if (
        deepest.start is not None
        and deepest.end is not None
        and deepest.start <= start < end <= deepest.end
    ):
        return f".snippets/{deepest.target}", overlapping
    # A passage can span both the parent and one or more includes.
    return None, overlapping


class EvidenceResolver:
    """Resolve labels independently of ranks and reuse parsed pages across questions."""

    def __init__(
        self, corpus: Path, chunks: Collection[Chunk] = (), *, track_origins: bool = False
    ) -> None:
        self.corpus = corpus
        self.revision = corpus_revision(corpus)
        self.docs: dict[str, ParsedDocument | None] = {}
        self.includes: dict[str, list[IncludeOutcome]] = {}
        self.track_origins = track_origins
        self.chunks_by_path: dict[str, list[Chunk]] = defaultdict(list)
        for chunk in chunks:
            self.chunks_by_path[chunk.doc_path].append(chunk)

    def map(self, case: Record) -> list[Record]:
        return [self.resolve(span) for span in case["evidence"]]

    def _parse(self, name: str) -> ParsedDocument | None:
        if name not in self.docs:
            path = confined(self.corpus, name)
            includes: list[IncludeOutcome] = []
            self.docs[name] = (
                parse_file(path, self.corpus, outcomes=includes) if path.is_file() else None
            )
            self.includes[name] = includes
        return self.docs[name]

    def resolve(self, span: Record) -> Record:
        name = span["path"]
        exists = confined(self.corpus, name).is_file()
        resolved: Record = {**span, "source": exists, "parsed": False, "ids": []}
        if span.get("revision") is not None and span["revision"] != self.revision:
            return {**resolved, "resolution": "revision_mismatch"}
        doc = self._parse(name)
        if doc is None:
            return {**resolved, "resolution": "no_indexable_source" if exists else "source_missing"}

        quote = normalized(span["quote"])
        if "id" not in span:
            # Preserve the historical text-only lookup and supplied oracle quotes.
            return {
                **resolved,
                "parsed": quote in normalized(doc.text),
                "ids": [
                    c.chunk_id for c in self.chunks_by_path[name] if quote in normalized(c.text)
                ],
            }

        # Match with flexible whitespace but retain exact character offsets and source text.
        pattern = r"\s+".join(map(re.escape, quote.split()))
        matches = [match.span() for match in re.finditer(pattern, doc.text)]
        if "char_start" in span:
            matches = [pair for pair in matches if pair == (span["char_start"], span["char_end"])]
        if "heading" in span:
            bounds = [
                (start, start + len(body))
                for heading, start, body, _ in _split_sections(doc.text)
                if list(heading) == span["heading"]
            ]
            matches = [
                (start, end)
                for start, end in matches
                if any(left <= start < end <= right for left, right in bounds)
            ]
        if snippet := span.get("snippet_path"):
            scoped = [
                (start, end)
                for start, end in matches
                if _span_origin(name, self.includes[name], start, end)[0] == snippet
            ]
            if matches and not scoped:
                return {**resolved, "resolution": "snippet_origin_unresolved"}
            matches = scoped
        if len(matches) != 1:
            return {**resolved, "resolution": "ambiguous_span" if matches else "span_missing"}

        start, end = matches[0]
        provenance: Record = {}
        if self.track_origins or snippet:
            origin, overlapping = _span_origin(name, self.includes[name], start, end)
            provenance = {
                "origin": origin,
                "included_ranges": [
                    {"path": f".snippets/{i.target}", "start": i.start, "end": i.end}
                    for i in overlapping
                ],
                "resolved_heading": next(
                    (
                        list(heading)
                        for heading, left, body, _ in _split_sections(doc.text)
                        if left <= start < end <= left + len(body)
                    ),
                    None,
                ),
            }
        return {
            **resolved,
            **provenance,
            "parsed": True,
            "resolution": "resolved",
            "source_text": doc.text[start:end],
            "resolved_start": start,
            "resolved_end": end,
            "ids": [
                chunk.chunk_id
                for chunk in self.chunks_by_path[name]
                if 0 <= chunk.char_start <= start < end <= chunk.char_end <= len(doc.text)
                and chunk.text == doc.text[chunk.char_start : chunk.char_end]
            ],
        }


def audit_splits(datasets: Sequence[Path], legacy: Sequence[Path]) -> dict[str, list[Record]]:
    """Check exact overlaps. Reviewers must also inspect paraphrases and shared facts."""
    groups: dict[str, str] = {}
    seen_ids: set[str] = set()
    seen: dict[tuple[str, ...], str] = {}
    legacy_keys = {
        key
        for path in legacy
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
        for key in leak_keys(json.loads(line))
    }
    rows_by_split: dict[str, list[Record]] = defaultdict(list)
    for path in datasets:
        for case in load_cases(path):
            if "schema_version" not in case:
                raise ValueError(f"{path.name} requires versioned benchmark labels")
            split = case["split"]
            group = case["group_id"]
            if case["id"] in seen_ids:
                raise ValueError(f"duplicate question ID {case['id']}")
            seen_ids.add(case["id"])
            if groups.setdefault(group, split) != split:
                raise ValueError(f"group {group} crosses split boundaries")
            for key in leak_keys(case):
                if split == "test" and key in legacy_keys:
                    raise ValueError(f"{case['id']} overlaps legacy and test")
                previous = seen.setdefault(key, split)
                if previous != split:
                    raise ValueError(f"{case['id']} overlaps {previous} and {split}")
            rows_by_split[split].append(case)
    return dict(rows_by_split)


def leak_keys(case: Record) -> set[tuple[str, ...]]:
    return {
        ("id", case["id"]),
        ("question", normalized(case["question"].casefold())),
        *(
            ("span", span["path"], normalized(span["quote"].casefold()))
            for span in case.get("evidence", [])
        ),
    }


class ClaimAssessment(Annotation):
    text: str = Field(min_length=1)
    verdict: Literal["supported", "contradicted", "insufficient", "uncertain"]
    supporting_refs: list[str] = Field(default_factory=list)


class AnswerReview(Annotation):
    schema_version: Literal[1]
    reviewer: str = Field(min_length=1)
    correct: StrictBool
    required_claims_met: list[str]
    claims: list[ClaimAssessment]
    note: str | None = None


def read_review(case: Record, reply: Record) -> AnswerReview | None:
    values = reply.get("review")
    if not isinstance(values, dict) or "schema_version" not in values:
        return None
    review = AnswerReview.model_validate(values)
    required = {claim["id"] for claim in case.get("required_claims", ())}
    if not set(review.required_claims_met) <= required:
        raise ValueError("review references an unknown required claim")
    refs = {citation["ref"] for citation in reply.get("citations", ())}
    for claim in review.claims:
        if not set(claim.supporting_refs) <= refs:
            raise ValueError("review references an unknown citation")
        if claim.verdict != "supported" and claim.supporting_refs:
            raise ValueError("only a supported claim can have supporting citations")
    return review


def rank_metrics(alternatives: Sequence[Sequence[Record]], ranked: Sequence[str]) -> Record:
    """Count each labeled span at most once and score the best admissible set per metric."""
    hit = recall = complete = mrr = ndcg = 0.0
    graded = False
    for group in alternatives:
        remaining = list(group)
        seen = 0
        dcg = 0.0
        grade_available = all(span.get("relevance") is not None for span in group)
        for rank, chunk_id in enumerate(ranked, 1):
            matched = [span for span in remaining if chunk_id in span["ids"]]
            if not matched:
                continue
            mrr = max(mrr, 1 / rank)
            remaining = [span for span in remaining if span not in matched]
            seen += len(matched)
            if grade_available:
                dcg += (2 ** max(span["relevance"] for span in matched) - 1) / math.log2(rank + 1)
        if grade_available:
            graded = True
            grades = sorted((span["relevance"] for span in group), reverse=True)[: len(ranked)]
            ideal = sum((2**grade - 1) / math.log2(i + 2) for i, grade in enumerate(grades))
            ndcg = max(ndcg, dcg / ideal if ideal else 0)
        hit = max(hit, float(seen > 0))
        recall = max(recall, seen / len(group))
        complete = max(complete, float(not remaining))
    return {
        "hit": hit,
        "recall": recall,
        "complete": complete,
        "mrr": mrr,
        "ndcg": ndcg if graded else None,
    }


def paired_interval(
    groups: dict[str, list[float]], *, seed: int = 0, draws: int = 2000
) -> list[float] | None:
    """Paired group bootstrap. Few independent groups do not support an interval."""
    if len(groups) < 8:
        return None
    rng = random.Random(seed)
    units = [groups[key] for key in sorted(groups)]
    means = []
    for _ in range(draws):
        sample = rng.choices(units, k=len(units))
        means.append(sum(map(sum, sample)) / sum(map(len, sample)))
    means.sort()
    return [means[math.floor((draws - 1) * bound)] for bound in (0.025, 0.975)]
