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

## Completion report

### Coverage and publication

D04 adds per-include diagnostics and a read-only `eval.compare --audit-ingestion` gate. The audit checks the candidate's generation, document records, retained payloads, and exact evidence spans against the pinned source. Per-inclusion offsets are computed from the source when auditing. D05 and D18 retain the existing chunker, archive format, fingerprint contract and transaction.

| Control | Discovered | Parsed | Empty | Stored chunks | Exact duplicates dropped | Required spans indexed |
|---|---:|---:|---:|---:|---:|---:|
| Baseline hash archive | 1,212 | 1,207 | 5 | 14,214 | 98 | Historical control |
| Full hash candidate | 1,212 | 1,207 | 5 | 14,220 | 98 | 83 / 83 |
| Incremental hash upgrade | 1,212 | 1,207 | 5 | 14,220 | 98 across the archive | 83 / 83 |
| Unchanged hash repeat | 1,212 | 1,207 | 5 | 14,220 | 98 across the archive | 83 / 83 |

The corpus contains 276 snippet files at `46d8d465c12b0a14413b755dca41e57e0f78f4d5` with SHA-256 `274ce96ff10c9bae3f6447c4c04429b9249ae623e7afa26cf040757751b1a4b0`. The 83 required spans comprise 77 across the approved development and validation labels and six from the historical regression. The predicate rule resolves to `.snippets/_incremental-predicates.md`, parent heading `About incremental_predicates`, cleaned offsets 5374–5485, and chunk `0ba81359c1914d2b76d675bf`.

The incremental upgrade replaced 32 chunks on `docs/build/semantic-models.md` with 38 and kept 14,182 other payloads identical. It embedded 38 vectors. The unchanged repeat skipped all 1,207 nonempty documents, embedded zero vectors, and retained generation `adcca9f262fd4de79ad5c2ca28874683`. The hash ingestion fingerprint remained `00f56461551880dec9772d715b6f70097804f8b0a9a91b2a93a8e71dc7f1505a`. The audit manifest additionally records the parser and chunker digests, corpus digest, effective and archived fingerprints, and archive and dataset digests.

| Historical unresolved reference | Disposition at the pinned revision |
|---|---|
| `\_sl-course.md` in `docs/build/semantic-models.md` | Expanded `_sl-course.md` at cleaned offsets 1789–2477 |
| `\_sl-measures-parameters.md` in the same page | Expanded `_sl-measures-parameters.md` at 22416–24344 |
| `\_metrics-dependencies.md` in the same page | Expanded `_metrics-dependencies.md` at 25165–27406 |
| `_mcp-tools-from-readme.md` | Absent upstream, documented outside the release evidence pack |
| `_functions-table-bigquery.md` | Absent upstream, documented outside the release evidence pack |
| `_functions-table-snowflake.md` | Absent upstream, documented outside the release evidence pack |

The full inventory reported 543 nonempty expansions, 207 unused imports, one empty target and three absent targets. The documented exceptions match the three absent targets exactly. Spot checks traced the predicate SQL, its parent heading, semantic-model Markdown table rows, and the incremental models admonition body into kept chunks. The existing cleaner retains some titled admonition marker lines, including `:::tip Optimizing your incremental model`. The body survives that markup fidelity gap.

### Reproduction and checks

The reports and indexes are local scratch artifacts under `data/comparison/m3-ingestion/`. `before/heldout.json` is the pre-fix hash comparison. `after/audit-full.json`, `upgrade/audit.json` and `after/audit-incremental.json` contain the full, upgrade and unchanged manifests. The gate rejected the pre-fix archive on a manifest and payload mismatch for `docs/build/semantic-models.md` and returned exit 1. Its diagnostics are in `before/audit-rejected.json`. The prior hash generation `cca61b84d24147e6b8d8f7fb48571433` remains in `before/fake` for rollback. The original Ollama generation `5c3b1b7b0daa4a74a3a44160dcf79011` remains in `data/comparison/m0.osAnoi/index/ollama` with SHA-256 `54a3409c9582ee8e46a3280a032e4545daedd93706eda32080b82436ce04866b`.

```bash
m3_dir=data/comparison/m3-ingestion
m3_corpus="$m3_dir/corpus"
PYTHONHASHSEED=0 .venv/bin/python -m eval.compare --offline \
  --corpus "$m3_corpus" --dataset eval/heldout.jsonl \
  --workdir "$m3_dir/upgrade" --out "$m3_dir/upgrade/heldout.json"
.venv/bin/python -m eval.compare --offline --corpus "$m3_corpus" \
  --workdir "$m3_dir/upgrade" --previous-index "$m3_dir/before/fake" \
  --audit-ingestion eval/benchmark_dev.jsonl eval/benchmark_validation.jsonl eval/heldout.jsonl \
  --include-gaps eval/ingestion_gaps.json --out "$m3_dir/upgrade/audit.json"
for m3_split in benchmark_dev benchmark_validation; do
  PYTHONHASHSEED=0 .venv/bin/python -m eval.compare --offline --require-reviewed \
    --corpus "$m3_corpus" --dataset "eval/$m3_split.jsonl" \
    --workdir "$m3_dir/after" --out "$m3_dir/after/$m3_split.json"
done
```

The offline candidate matched the pre-fix historical run and the M2-approved development and validation runs on per-arm ranked and packed evidence totals and trial status. One development question (`resource-configs-alias`) changed its top-five list in the lexical reranking arm. The other 331 arm rankings were identical at that cutoff. Hybrid, BM25 and Hybrid with lexical reranking cited the predicate in both hash archives. The hash dense arm missed it in both. These deterministic runs verify pipeline behavior. The full backend suite passed 281 tests with `PYTEST_ADDOPTS= .venv/bin/pytest -o addopts= -q`. `make lint`, `make typecheck`, `.venv/bin/ruff format --check .` and the isolated offline smoke check passed. The smoke check returned hit@5 of 1.0 in all six configurations. Regression coverage exercises escaped and nested imports, wrong-source evidence, deduplication at the labeled heading, empty and zero-kept pages, pruned and unchanged documents, and audit failure with both archives preserved. The existing transaction suite covers unreadable documents, truncated migration, provider failure, cross-process locks, concurrent snapshots and mocked Qdrant publication.

### Local Ollama candidate

The full build published 14,220 chunks with zero failed documents. The repeat skipped all 1,207 nonempty documents and embedded zero vectors. The read-only audit passed 83 of 83 required spans on generation `61a4ad6781a84678915aac45e96a883f`, archive SHA-256 `0b7e615ac5ccfd5a3a5d8329d5a26f6a8662053f456ebcd5e153e35a41a91fd4`. Its ingestion fingerprint `bdcbebeb90a2b096cc34191d0f68dfb0ef7d2bc52b45293e2bf98a13cb4a9ebe` matches the prior live archive's settings. The full build took about 18 minutes on this machine. The runtime, model and effective comparison settings are recorded in the live comparison manifest.

```bash
PYTHONHASHSEED=0 RAG_VECTOR_STORE=local .venv/bin/python -m eval.compare \
  --corpus data/comparison/m0.osAnoi/corpus --dataset eval/heldout.jsonl \
  --workdir "$m3_dir/live-after" --out "$m3_dir/live-after/heldout.json"
RAG_VECTOR_STORE=local .venv/bin/python -m eval.compare --corpus "$m3_corpus" \
  --workdir "$m3_dir/live-after" --previous-index "$m3_dir/live-after/ollama-before-incremental" \
  --audit-ingestion eval/benchmark_dev.jsonl eval/benchmark_validation.jsonl eval/heldout.jsonl \
  --include-gaps eval/ingestion_gaps.json --out "$m3_dir/live-after/audit.json"
```

The `live-after/ollama-before-incremental` snapshot was taken before rerunning `scripts.ingest_cli ingest` with explicit Ollama embedding and chat settings and the published candidate index path. `live-after/ingest-incremental.json` records its actual statistics. Publication took place in scratch with the prior configuration and generation available for rollback.

| Arm | Supported / 6 | Incorrect | Unsupported | Missed | Appropriate abstentions / 2 |
|---|---:|---:|---:|---:|---:|
| Hybrid | 6 | 0 | 0 | 0 | 2 |
| Dense | 6 | 0 | 0 | 0 | 2 |
| BM25 | 5 | 1 | 0 | 0 | 2 |
| Hybrid + lexical reranking | 3 | 0 | 2 | 1 | 2 |

The candidate matched the reviewed M0 planning repeat on all outcome counts. All four arms cited the predicate rule and produced a supported answer. All six gold-context answers were supported. There were zero execution errors. The review carried forward exact matches of answer, status and cited excerpts and checked nine changed responses against their citations. The BM25 freshness response still narrowed the selector to one table. Lexical reranking still missed freshness and made unsupported additional claims on clean and backfill.

The run used Ollama 0.40.18 with the M0 chat and embedding model digests, the same prompt and per-arm settings, and the historical eight-question dataset. The local configuration ran the lexical reranking arm first, and chat loaded on the first request. The small sample and different order and warm state limit latency comparisons. The raw comparison, machine-readable reviews and rendered table are in `live-after/heldout.json`, `live-after/heldout-reviewed.json` and `live-after/heldout-reviewed.md`.

**M3 complete.** The isolated Ollama archive is eligible as M4's audited index. The three missing upstream snippet targets and titled-admonition markup gap remain recorded. The protected final split stays reserved for M6.
