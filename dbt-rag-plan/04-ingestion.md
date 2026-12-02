# M3 — Evidence-preserving ingestion and corpus validation

## Objective

Make document and span coverage auditable from the pinned upstream tree through the release index. Retain the existing parser, chunker and transaction (D04–D05, D18).

## Current repository state

The pinned fetch includes Markdown/MDX docs and snippets. The parser expands bounded `/snippets/` imports and preserves fenced and inline code. The chunker tracks headings and exact offsets into cleaned, expanded page text. It retains intact oversized code up to a hard limit. Source paths and included snippet names exist. Cleaned offsets alone cannot determine exact snippet ownership or raw-file line offsets. Chunk quality reports exact duplicate and other drops. The staged archive stores per-document hashes/counts, including parsed documents with zero kept chunks. Discovery and abort paths have distinct checks. Current unresolved-snippet statistics are aggregate. The corrected corpus contains all six labeled spans, including the predicate rule. That rule reached every live arm. Six other unresolved references require classification (three escaped references and three missing source files per the historical audit).

The planning audit reproduced the six unresolved references on the pinned corpus. `docs/build/semantic-models.md` references `\\_sl-course.md`, `\\_sl-measures-parameters.md` and `\\_metrics-dependencies.md`. The corresponding unescaped files exist. The pinned snippet directory lacks `_mcp-tools-from-readme.md`, `_functions-table-bigquery.md` and `_functions-table-snowflake.md`, referenced by the MCP tools, BigQuery function support and Snowflake function support pages, respectively.

## Relevant existing files and contracts

[`fetch_corpus.sh`](../scripts/fetch_corpus.sh), [`publish_corpus.py`](../scripts/publish_corpus.py), [`clean_markdown` / `parse_file`](../app/ingestion/parser.py#L65-L224), [`chunk_document`](../app/ingestion/chunker.py#L193-L244), [`check_chunks`](../app/ingestion/quality.py), [`Manifest`](../app/ingestion/manifest.py), [`Ingestor`](../app/ingestion/indexer.py), [store](../app/retrieval/store.py) and [locks](../app/locking.py).

## Dependencies and prerequisites

Use M0 pinned docs and reports, M1 archive rules, M2 span schema and a release evidence pack drawn from public docs and development/regression cases. Keep test split labels outside ingestion config. Use scratch corpus/index locations and separate Qdrant collection namespaces if testing remote publication.

## Mandatory actions

- **D04** Extend existing diagnostics to account for every discovered page and include with relative path and reason. Cover parsed, skipped/unchanged, empty, zero kept, dropped, unresolved, failed and pruned outcomes with denominators. Incremental audits combine current discovery/parse outcomes with the loaded manifest and payloads, including unchanged pages. Record source revision, corpus digest, effective parser/chunk fingerprint and archive generation in the audit manifest. Preserve existing ingestion stats fields and bounded API responses.
- **D04** Audit the six known references at the historical SHA. Fix supported escaped include syntax only with a reproducing fixture and a constrained normalization rule. Decode recognized escape syntax once, then apply existing confinement, allowed extension, recursion and size checks. Explicitly classify absent upstream targets without fabricating text. Accept a documented upstream gap only if it does not affect release-required coverage.
- **D04** Validate required spans on the exact candidate archive after scratch publication and before activating it. Resolve revision, page, heading, exact cleaned quote/span and origin for required included evidence. Add per-inclusion provenance when the required span cannot otherwise be linked unambiguously to its originating snippet. Identify parsed-versus-indexed loss, deduplication and unsupported format. Run the audit via the existing `eval.compare` entry point using an additive audit mode and ingestion quality helpers. Fail with a nonzero exit on missing, unresolvable or dropped required evidence. Preserve the active serving release if the candidate audit fails.

## Mandatory experiments

No alternative chunker trial is required. Run full and incremental controls and inspect whether code, headings, Markdown tables and admonition bodies survive the pinned examples (D04–D05). Record fidelity gaps caused by cleanup or source format.

## Components to preserve

D05 preserves structure-aware/fixed controls, source-derived title and heading enrichment, exact spans, stable IDs for unchanged content and quality filtering. D18 preserves writer-only recovery, atomic publication, snapshot generation pairing, locks and validated Qdrant uploads. Keep the predicate expansion regression in place.

## Conditional actions and activation criteria

D27–D30 permit parent-child retrieval, alternate chunking, extra enrichment and semantic dedup only after the [specific triggers](08-optional.md#conditional-actions-and-activation-criteria). D61 permits reliable version/scope metadata filtering. Parser syntax changes beyond the proven supported include cases need a corpus trace and regression fixtures under D04. Persist new source fields only if validated labels cannot be resolved from existing provenance and the source artifact.

## Explicit non-actions

No full ingestion rewrite, runtime crawling, executing MDX/dbt commands, generated evidence or blanket full reindex per query (D05, D18, D29, D50, D58).

## Current-to-target replacement mapping

| Current | Target | ID |
|---|---|---|
| Parser and document-level snippet metadata | Same parser with actionable include diagnostics and supported escape handling where reproduced | D04–D05 |
| Chunk quality summary and per-doc manifest | Existing transaction plus an isolated coverage audit using source and kept spans | D04, D18 |
| `index.npz` and Qdrant collection generations | Same serving archive and readers | D18 |

## Proposed implementation sequence

1. Capture the full pinned source inventory and classify six unresolved references.
2. Add supported-escape regression and safe parser change if reproduced. Keep existing keys and offsets stable for unaffected text.
3. Implement distinct inventory and required-span audit using existing parser, store and dataset reader. Track source and chunk spans separately.
4. Build a full isolated candidate, repeat incremental ingestion, run required-evidence checks, exercise abort paths and compare retrieval with controls before handing the audited index to M4.

## Tests and evaluation methodology

Extend [ingestion tests](../tests/test_ingestion.py), [hardening](../tests/test_hardening.py) and [comparison](../tests/test_comparison.py). Cover predicate SQL, supported escaped paths, missing and nested includes, cycles, traversal/symlinks, size limits, Markdown tables/admonition bodies, zero-kept/empty/unreadable and unchanged docs, exact cleaned slice boundaries, wrong version/scope duplicates, failed embeddings and truncated migration. A missing required span must fail the audit without changing the prior release. Use the same generator and retrieval settings for quality comparisons.

## Acceptance criteria

All required release spans appear in the pinned source, parsed page and kept index, and resolve back to cited evidence. Every unresolved reference has a bounded diagnostic and disposition. Predicate passage remains intact and answers retain cited support. No silent corpus drops, partial commits, vector/manifest mismatch or incompatible reader state. Record aggregate and per-reason counts with reconciliation (D04–D05, D18).

## Compatibility and security requirements

D18 keeps publication and quarantine under writer locks, including corpus locking during ingestion, and prevents partial migrations from appearing complete. Keep existing public archive reading rules or version deliberately if provenance format changes. Treat docs as data, fence code, keep published paths and scores usable, and avoid logging credentials or raw sensitive content (D19).

## Rollback strategy

Keep prior corpus/config/index pointer and remote generation available. Switch to the matching prior release under operational coordination. Drain old readers before retiring Qdrant generations. Revert parser or schema changes independently and rebuild only when embedding representation or chunk schema requires it (D04, D18).

## Required completion report

Record corpus revision/digest, audit command and manifest, source/index counts, six include dispositions, required-span coverage, changed fingerprints, exact tests, before/after comparison, rollback generation, and open uncertainties.
