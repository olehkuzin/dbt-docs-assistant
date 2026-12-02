# M0 — Freeze baseline (MUST)

Reported historical results (six answerable, two private): BM25 4/6, 2.98s median; dense 5/6, 2.67s; hybrid 5/6, 2.95s; hybrid+lexical 3/6, 2.20s. All correctly abstained on two private questions, zero execution errors. Hybrid maximum 10.06s; eight observations do not support robust tail estimates. All missed incremental_predicates due to ingestion; the snippet fix is merged but not re-evaluated. Gold context yielded six correct answers.

## Actions
Use the [baseline runbook](../docs/development.md#rerun-the-corrected-corpus-baseline) on merged code, with an isolated corpus and comparison index. Root configuration may affect the Ollama arm settings, so record effective settings from the report.

Inventory actual files, entrypoints, tests, dependencies, storage, prompts, corpus revision and model digests. Save historical results separately. Record hardware, runtime, parameters, warm/cold state and seeds where supported. Snapshot current corrected corpus and index manifests; run all four existing methods with same corpus and questions. Save candidate IDs/ranks, final context, answers, citations, timings. Create regression fixtures including source/table scope, dbt clean defaults and missing evidence. Record baseline config and commit reference; tag only if appropriate and authorized.

## Non-actions
Do not change search parameters, models, prompts, chunking or storage during baseline capture. Do not fabricate historical corpus if unavailable.

## Gate
Record the command, manifest, inventory, and regression results. The serving arm must answer the predicate question with cited evidence from the fetched corpus. If the run cannot reach Ollama or fetch the corpus, record the blocker and keep this gate open. Keep the previous index and configuration for rollback.
