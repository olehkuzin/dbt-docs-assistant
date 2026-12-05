"""Read-only corpus and required-evidence gate for an isolated candidate archive."""

from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path

import yaml
from app.config import Settings
from app.ingestion import chunker, parser
from app.ingestion.manifest import DocRecord
from app.ingestion.quality import check_chunks
from app.models import Chunk
from app.retrieval.store import LocalVectorStore

from eval.benchmark import (
    REVISION,
    EvidenceResolver,
    Record,
    confined,
    corpus_revision,
    load_cases,
    normalized,
)
from eval.manifest import file_sha256
from eval.run_eval import corpus_digest

HISTORICAL = Path(__file__).with_name("heldout.jsonl")


def load_release_evidence(paths: Sequence[Path]) -> tuple[list[Record], list[Record]]:
    cases: list[Record] = []
    datasets = []
    seen: set[str] = set()
    for path in paths:
        digest = file_sha256(path)
        historical = path.resolve() == HISTORICAL.resolve()
        rows = load_cases(path, require_reviewed=not historical)
        if file_sha256(path) != digest:
            raise ValueError(f"{path.name} changed while loading evidence")
        for case in rows:
            if not historical and case["split"] not in {"dev", "validation"}:
                raise ValueError("ingestion audit accepts development and validation labels only")
            if case["id"] in seen:
                raise ValueError(f"duplicate release-evidence case: {case['id']}")
            seen.add(case["id"])
            if historical:
                case["evidence"] = [
                    {"id": f"legacy-{index}", **span}
                    for index, span in enumerate(case["evidence"], start=1)
                ]
                if case["id"] == "predicate":
                    case["evidence"][0]["snippet_path"] = ".snippets/_incremental-predicates.md"
        cases.extend(rows)
        datasets.append({"path": path.name, "sha256": digest, "cases": len(rows)})
    if not any(case["evidence"] for case in cases):
        raise ValueError("ingestion audit requires release evidence spans")
    return cases, datasets


def load_gap_dispositions(path: Path | None, revision: str | None) -> dict[tuple[str, str], str]:
    if path is None:
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or revision is None or data.get("revision") != revision:
        raise ValueError("include gap dispositions must match the pinned corpus revision")
    gaps: dict[tuple[str, str], str] = {}
    entries = data.get("missing_includes")
    if not isinstance(entries, list):
        raise ValueError("include gap dispositions require a missing_includes list")
    for entry in entries:
        if not isinstance(entry, dict) or not all(
            isinstance(entry.get(key), str) and entry[key].strip()
            for key in ("page", "target", "disposition")
        ):
            raise ValueError("each include gap requires a page, target and disposition")
        key = (entry["page"], entry["target"])
        if key in gaps:
            raise ValueError("duplicate include gap disposition")
        gaps[key] = entry["disposition"]
    return gaps


def read_archive(settings: Settings, directory: Path) -> tuple[LocalVectorStore, str]:
    archive = directory / "index.npz"
    digest = file_sha256(archive)
    store = LocalVectorStore(
        directory,
        settings.embedding_dim,
        f"{settings.embedding_provider}:{settings.embedding_model}",
    )
    store.load()
    if digest is None or not store.generation:
        raise ValueError(f"{directory.name}: {store.load_error or 'published archive required'}")
    if file_sha256(archive) != digest:
        raise ValueError(f"{directory.name}: archive changed while loading")
    return store, digest


def records(store: LocalVectorStore) -> dict[str, DocRecord]:
    entries = [DocRecord.from_dict(item) for item in store.manifest_data["docs"]]
    result = {entry.rel_path: entry for entry in entries}
    if len(result) != len(entries) or len({entry.doc_id for entry in entries}) != len(entries):
        raise ValueError("duplicate document in archive manifest")
    return result


def audit_ingestion(
    settings: Settings,
    paths: Sequence[Path],
    *,
    previous_dir: Path | None = None,
    gaps_path: Path | None = None,
) -> Record:
    cases, datasets = load_release_evidence(paths)
    store, archive_sha = read_archive(settings, settings.index_dir)
    previous = read_archive(settings, previous_dir) if previous_dir is not None else None
    corpus = settings.corpus_dir
    resolver = EvidenceResolver(corpus, store.all_chunks(), track_origins=True)
    revision = resolver.revision
    gaps = load_gap_dispositions(gaps_path, revision)
    fingerprint = settings.ingestion_fingerprint()
    failures: list[Record] = []
    if revision is None or not re.fullmatch(REVISION, revision):
        failures.append({"reason": "unpinned_corpus"})
    if store.fingerprint != fingerprint:
        failures.append({"reason": "archive_fingerprint_mismatch"})

    page_paths: list[Path] = []
    snippets: list[str] = []
    digest: str | None = None
    try:
        page_paths = parser.discover_docs(corpus)
        snippet_root = corpus / ".snippets"
        if snippet_root.is_symlink():
            raise OSError("symlink snippet root is unsupported")
        if snippet_root.is_dir():
            snippets = [
                path.relative_to(corpus).as_posix() for path in parser.discover_docs(snippet_root)
            ]
        digest = corpus_digest(corpus)
    except OSError:
        failures.append({"reason": "corpus_inventory_failed"})
    if not page_paths:
        failures.append({"reason": "no_documents_discovered"})

    archived = records(store)
    before = records(previous[0]) if previous is not None else {}
    raw_by_page: dict[str, list[Chunk]] = {}
    dropped_by_page: dict[str, dict[str, str]] = {}
    pages = []
    includes = []
    used_gaps: set[tuple[str, str]] = set()
    discovered: set[str] = set()
    evidence_paths = {span["path"] for case in cases for span in case["evidence"]}
    for path in page_paths:
        name = path.relative_to(corpus).as_posix()
        discovered.add(name)
        row: Record = {"path": name}
        pages.append(row)
        record = archived.get(name)
        kept_on_disk = resolver.chunks_by_path.get(name, [])
        row["archived_chunks"] = len(kept_on_disk)
        outcomes: list[parser.IncludeOutcome] = []
        resolver.docs[name] = None
        resolver.includes[name] = outcomes
        try:
            if path.stat().st_size > settings.max_document_bytes:
                row["reason"] = "document_size_limit"
                raise ValueError("document exceeds size limit")
            doc = parser.parse_file(path, corpus, outcomes=outcomes)
            resolver.docs[name] = doc
            if doc is None:
                row["outcome"] = "empty"
                if record is not None or kept_on_disk:
                    failures.append({"path": name, "reason": "empty_page_has_archive_state"})
                continue
            row["parsed"] = True
            raw = chunker.chunk_document(doc, settings)
            kept, quality = check_chunks(raw, settings)
            dropped = {issue.chunk_id: issue.rule for issue in quality.dropped}
            if name in evidence_paths:
                raw_by_page[name] = raw
                dropped_by_page[name] = dropped
            row.update(
                outcome="indexed" if kept else "zero_kept",
                operation=(
                    "unchanged"
                    if previous is not None
                    and previous[0].fingerprint == fingerprint
                    and (prior := before.get(name)) is not None
                    and prior.content_hash == doc.content_hash
                    else "processed"
                ),
                generated_chunks=len(raw),
                expected_chunks=len(kept),
                dropped_chunks=[{"id": key, "reason": value} for key, value in dropped.items()],
            )
            expected_record = DocRecord(
                doc.doc_id, name, doc.content_hash, len(kept), len(doc.text.split())
            )
            if record != expected_record:
                failures.append({"path": name, "reason": "manifest_mismatch"})
            if {c.chunk_id: c.to_payload() for c in kept} != {
                c.chunk_id: c.to_payload() for c in kept_on_disk
            }:
                failures.append({"path": name, "reason": "payload_mismatch"})
        except (OSError, ValueError, yaml.YAMLError) as exc:
            # Ingestion aborts on a broken page. The audit still inventories the rest.
            row["outcome"] = "failed"
            row.setdefault(
                "reason",
                "chunking_failed"
                if row.get("parsed")
                else "unreadable"
                if isinstance(exc, OSError)
                else "parse_failed",
            )
            failures.append({"path": name, "reason": "page_failed"})
        finally:
            for include in outcomes:
                include_row = {"page": name, **asdict(include)}
                if not row.get("parsed"):
                    include_row.update(start=None, end=None)
                if include.reason == "missing_upstream":
                    key = (name, include.target)
                    include_row["disposition"] = gaps.get(key)
                    if key in gaps:
                        used_gaps.add(key)
                    else:
                        failures.append(
                            {
                                "path": name,
                                "reason": "undispositioned_include",
                                "target": include.target,
                            }
                        )
                elif include.reason == "unsupported_target":
                    failures.append(
                        {"path": name, "reason": include.reason, "target": include.target}
                    )
                includes.append(include_row)

    archive_paths = archived.keys() | resolver.chunks_by_path.keys()
    for name in sorted(archive_paths - discovered):
        pages.append(
            {
                "path": name,
                "outcome": "stale",
                "archived_chunks": len(resolver.chunks_by_path.get(name, [])),
            }
        )
        failures.append({"path": name, "reason": "undiscovered_archive_page"})
    for name in sorted(before.keys() - archive_paths):
        if name in discovered:
            # A previously indexed page can also have become empty.
            next(row for row in pages if row["path"] == name)["operation"] = "pruned"
        else:
            pages.append({"path": name, "outcome": "pruned", "operation": "pruned"})
    for page, target in sorted(gaps.keys() - used_gaps):
        failures.append({"path": page, "target": target, "reason": "unused_gap_disposition"})

    evidence = []
    for case in cases:
        for span in case["evidence"]:
            hit = audit_span(resolver, {"revision": revision, **span}, raw_by_page, dropped_by_page)
            evidence.append({"case_id": case["id"], **hit})
            if not hit["ids"]:
                failures.append(
                    {"case_id": case["id"], "span": span["id"], "reason": hit["resolution"]}
                )

    try:
        if digest != corpus_digest(corpus) or revision != corpus_revision(corpus):
            failures.append({"reason": "corpus_changed_during_audit"})
    except (OSError, ValueError):
        failures.append({"reason": "corpus_changed_during_audit"})
    if archive_sha != file_sha256(settings.index_dir / "index.npz"):
        failures.append({"reason": "archive_changed_during_audit"})
    if (
        previous is not None
        and previous_dir is not None
        and previous[1] != file_sha256(previous_dir / "index.npz")
    ):
        failures.append({"reason": "previous_archive_changed_during_audit"})

    return {
        "schema_version": 1,
        "passed": not failures,
        "manifest": {
            "revision": revision,
            "corpus_sha256": digest,
            "parser_sha256": file_sha256(Path(parser.__file__)),
            "chunker_sha256": file_sha256(Path(chunker.__file__)),
            "max_document_bytes": settings.max_document_bytes,
            "effective_ingestion_fingerprint": fingerprint,
            "archive_fingerprint": store.fingerprint,
            "archive_generation": store.generation,
            "archive_sha256": archive_sha,
            "previous_generation": previous[0].generation if previous is not None else None,
            "previous_archive_sha256": previous[1] if previous is not None else None,
            "datasets": datasets,
        },
        "counts": {
            "discovered_pages": len(discovered),
            "parsed_pages": sum(bool(row.get("parsed")) for row in pages),
            "snippet_files": len(snippets),
            "page_outcomes": dict(Counter(row["outcome"] for row in pages)),
            "page_operations": dict(
                Counter(row["operation"] for row in pages if "operation" in row)
            ),
            "archive_docs": len(archived),
            "archive_chunks": store.count(),
            "generated_chunks": sum(row.get("generated_chunks", 0) for row in pages),
            "dropped_chunks": dict(
                Counter(item["reason"] for row in pages for item in row.get("dropped_chunks", []))
            ),
            "include_outcomes": dict(Counter(row["reason"] for row in includes)),
            "required_spans": len(evidence),
            "source_pages_for_spans": sum(hit["source"] for hit in evidence),
            "source_spans": sum(hit["source_span"] for hit in evidence),
            "parsed_spans": sum(hit["parsed"] for hit in evidence),
            "indexed_spans": sum(bool(hit["ids"]) for hit in evidence),
        },
        "pages": pages,
        "snippet_files": snippets,
        "includes": includes,
        "evidence": evidence,
        "failures": failures,
    }


def audit_span(
    resolver: EvidenceResolver,
    span: Record,
    raw: dict[str, list[Chunk]],
    dropped: dict[str, dict[str, str]],
) -> Record:
    name = span["path"]
    try:
        hit = resolver.resolve(span)
        hit["source_span"] = hit["parsed"]
        if hit["resolution"] in {
            "span_missing",
            "snippet_origin_unresolved",
            "no_indexable_source",
        }:
            source = confined(resolver.corpus, span.get("snippet_path") or name)
            if source.is_file() and normalized(span["quote"]) in normalized(
                source.read_text(encoding="utf-8", errors="replace")
            ):
                hit["source_span"] = True
                if hit["resolution"] != "snippet_origin_unresolved":
                    hit["resolution"] = "parser_or_heading_loss"
    except (OSError, ValueError):
        return {
            **span,
            "source": False,
            "source_span": False,
            "parsed": False,
            "ids": [],
            "resolution": "source_unreadable",
        }
    if hit["ids"] or not hit["parsed"]:
        return hit
    start, end = hit["resolved_start"], hit["resolved_end"]
    covering = [
        chunk for chunk in raw.get(name, ()) if chunk.char_start <= start < end <= chunk.char_end
    ]
    quality_drops = {
        chunk.chunk_id: dropped[name][chunk.chunk_id]
        for chunk in covering
        if chunk.chunk_id in dropped.get(name, {})
    }
    if not covering:
        reason = "chunking_loss"
    elif len(quality_drops) == len(covering):
        reason = "quality_drop"
    else:
        reason = "archive_missing_span"
    return {**hit, "resolution": reason, "quality_drops": quality_drops}
