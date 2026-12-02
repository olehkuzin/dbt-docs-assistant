# M0 — Freeze baseline (MUST)

Reported historical results (six answerable, two private): BM25 4/6, 2.98s median; dense 5/6, 2.67s; hybrid 5/6, 2.95s; hybrid+lexical 3/6, 2.20s. All correctly abstained on two private questions, zero execution errors. Hybrid maximum 10.06s; eight observations do not support robust tail estimates. All missed incremental_predicates due to ingestion; the snippet fix is merged but not re-evaluated. Gold context yielded six correct answers.

## Actions
Use the [baseline runbook](../docs/development.md#rerun-the-corrected-corpus-baseline) on merged code, with an isolated corpus and comparison index. Root configuration may affect the Ollama arm settings, so record effective settings from the report.

Inventory actual files, entrypoints, tests, dependencies, storage, prompts, corpus revision and model digests. Save historical results separately. Record hardware, runtime, parameters, warm/cold state and seeds where supported. Snapshot current corrected corpus and index manifests; run all four existing methods with same corpus and questions. Save candidate IDs/ranks, final context, answers, citations, timings. Create regression fixtures including source/table scope, dbt clean defaults and missing evidence. Record baseline config and commit reference; tag only if appropriate and authorized.

## Non-actions
Do not change search parameters, models, prompts, chunking or storage during baseline capture. Do not fabricate historical corpus if unavailable.

## Gate
Record the command, manifest, inventory, and regression results. The serving arm must answer the predicate question with cited evidence from the fetched corpus. If the run cannot reach Ollama or fetch the corpus, record the blocker and keep this gate open. Keep the previous index and configuration for rollback.

## Progress on the corrected baseline

| Check | Result |
| --- | --- |
| Pinned source for the targeted check | dbt docs `46d8d465c12b0a14413b755dca41e57e0f78f4d5`. Fetched the four labeled source pages and all three directly imported snippets from this revision. Published them with `scripts.publish_corpus` to an isolated directory |
| Code and data | Baseline command ran at `9e65a19`, whose application files match merged main at `73decdc`. Subset corpus SHA-256 `9248ec36385d6c5258db4749c27d7f9f76b031cea116972f57de797becb7bfa4`. Dataset SHA-256 `68d3526b161582cdf9aed318bbfc895faab41666f2fae76a6e5963f12592b2ff` |
| Deterministic check | Ran `eval.compare --offline --corpus <subset-corpus> --dataset eval/heldout.jsonl --workdir <scratch-index> --out <report>`. All four retrieval arms parsed, indexed, packed and cited the predicate rule. Hybrid packed all six labeled spans |
| Regression checks | `.venv/bin/pytest tests/test_comparison.py tests/test_ingestion.py tests/test_retrieval.py` passed 45 tests. `.venv/bin/ruff check app eval scripts tests` passed |
| Full pinned corpus | Blocked in the agent shell. `scripts/fetch_corpus.sh` could not resolve `github.com` |
| Real model run | Blocked in the agent shell. Local Ollama requests to `127.0.0.1:11434` failed with `Operation not permitted`. No new answer or latency measurements |

The local offline report is saved as `eval/reports/comparison-m0-subset-offline.json`. This small corpus establishes that the snippet fix reaches generation on the labeled sources. It omits the competing passages from the full corpus. Resume the full local run with the pinned revision above and record the serving model digests and warm or cold state. M0 remains open.
