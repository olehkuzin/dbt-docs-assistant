# M0 — Freeze baseline (MUST)

Reported historical results (six answerable, two private): BM25 4/6, 2.98s median; dense 5/6, 2.67s; hybrid 5/6, 2.95s; hybrid+lexical 3/6, 2.20s. All correctly abstained on two private questions, zero execution errors. Hybrid maximum 10.06s; eight observations do not support robust tail estimates. All missed incremental_predicates due to ingestion; the snippet fix is merged but not re-evaluated. Gold context yielded six correct answers.

## Actions
Use the [baseline runbook](../docs/development.md#rerun-the-corrected-corpus-baseline) on merged code, with an isolated corpus and comparison index. Root configuration may affect the Ollama arm settings, so record effective settings from the report.

Inventory actual files, entrypoints, tests, dependencies, storage, prompts, corpus revision and model digests. Save historical results separately. Record hardware, runtime, parameters, warm/cold state and seeds where supported. Snapshot current corrected corpus and index manifests; run all four existing methods with same corpus and questions. Save candidate IDs/ranks, final context, answers, citations, timings. Create regression fixtures including source/table scope, dbt clean defaults and missing evidence. Record baseline config and commit reference; tag only if appropriate and authorized.

## Non-actions
Do not change search parameters, models, prompts, chunking or storage during baseline capture. Do not fabricate historical corpus if unavailable.

## Gate
Record the command, manifest, inventory, and regression results. The serving arm must answer the predicate question with cited evidence from the fetched corpus. If the run cannot reach Ollama or fetch the corpus, record the blocker and keep this gate open. Keep the previous index and configuration for rollback.

## Earlier offline preflight

| Check | Result |
| --- | --- |
| Pinned source for the targeted check | dbt docs `46d8d465c12b0a14413b755dca41e57e0f78f4d5`. Fetched the four labeled source pages and all three directly imported snippets from this revision. Published them with `scripts.publish_corpus` to an isolated directory |
| Code and data | Baseline command ran at `9e65a19`, whose application files match merged main at `73decdc`. Subset corpus SHA-256 `9248ec36385d6c5258db4749c27d7f9f76b031cea116972f57de797becb7bfa4`. Dataset SHA-256 `68d3526b161582cdf9aed318bbfc895faab41666f2fae76a6e5963f12592b2ff` |
| Deterministic check | Ran `eval.compare --offline --corpus <subset-corpus> --dataset eval/heldout.jsonl --workdir <scratch-index> --out <report>`. All four retrieval arms parsed, indexed, packed and cited the predicate rule. Hybrid packed all six labeled spans |
| Regression checks | `.venv/bin/pytest tests/test_comparison.py tests/test_ingestion.py tests/test_retrieval.py` passed 45 tests. `.venv/bin/ruff check app eval scripts tests` passed |
| Full pinned corpus | Initially blocked in the agent shell. `scripts/fetch_corpus.sh` could not resolve `github.com` |
| Real model run | Initially blocked in the agent shell. Local Ollama requests to `127.0.0.1:11434` failed with `Operation not permitted`. No new answer or latency measurements |

The local offline report is saved as `eval/reports/comparison-m0-subset-offline.json`. This small corpus establishes that the snippet fix reaches generation on the labeled sources. It omits the competing passages from the full corpus. The full run below supersedes the earlier access blockers.

## Full Ollama baseline

M0 passed on 2026-12-02. The full corpus at `46d8d465c12b0a14413b755dca41e57e0f78f4d5` contained 1,212 docs and 276 snippet files. Ingestion wrote 14,214 chunks with zero failed documents. All six labeled spans appeared in the parsed corpus. All four retrieval arms packed and cited the restored predicate rule and generated a supported answer. All six gold-context answers were supported.

| Arm | Supported / 6 | Incorrect | Unsupported | Missed | Correct abstentions / 2 | Median |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Hybrid | 6 | 0 | 0 | 0 | 2 | 4.50 s |
| Dense | 5 | 0 | 1 | 0 | 2 | 4.09 s |
| BM25 | 5 | 1 | 0 | 0 | 2 | 4.45 s |
| Hybrid + lexical reranking | 3 | 0 | 2 | 1 | 2 | 4.17 s |

There were zero execution errors. BM25 returned a table selector for the whole-source freshness question. Dense gave the requested selector and added a claim about the newer command that its citations did not establish. Lexical reranking lost the freshness passage before the final five. Its backfill and clean answers added claims beyond the cited passages.

- **Run inputs.** Code `a1ef8d4`. Corpus SHA-256 `274ce96ff10c9bae3f6447c4c04429b9249ae623e7afa26cf040757751b1a4b0`. Ollama 0.40.18 on Apple M3 Max with 128 GiB RAM. Chat `qwen3.6:latest` digest `07d35212591fc27746f0a317c975a6d68754fb38e9053d82e25f06057af28522`, Q4_K_M. Embeddings `qwen3-embedding:0.6b` digest `ac6da0dfba84a81fdbfbaf330198c33cd77c4cdfc53e8bc50eb581914a15621d`, Q8_0.
- **Configuration.** Local `.env` enabled lexical reranking, so its arm ran first. All four arm parameters, reported model settings, and question labels match the earlier live comparison. Corpus and trial order differed. The first chat request included cold load and took 11.57 s.
- **Artifacts.** Local run directory `data/comparison/m0.osAnoi/` contains the pinned corpus, isolated index, `manifest.json`, and reviewed Markdown and JSON. Fetch and run with the commands in the [baseline runbook](../docs/development.md#rerun-the-corrected-corpus-baseline), using the pinned SHA above. The previous index and reports remain available for rollback and comparison.
- **Follow-up.** M1 can begin. M3 should track the six unresolved snippet references outside the labeled set. Three use escaped paths to files present in the snapshot. Three reference files absent from its snippet directory. Keep the eight questions as regression cases and use a broader validation set before changing retrieval defaults.
