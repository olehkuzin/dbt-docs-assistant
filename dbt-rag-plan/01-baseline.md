# M0 — Repository audit and reproducible baseline

## Objective

Archive the historical controls and confirm that the pinned, corrected corpus delivers the restored predicate evidence through the normal comparison path (D01).

## Current repository state

The original eight-question live run covered six answerable and two private-information questions. Every arm correctly abstained on both private questions. Zero execution errors were recorded. All four missed `incremental_predicates` because that corpus lacked the snippet. Gold context yielded six supported answers. With eight observations, the reported Hybrid p95 was the maximum, 10.06 s.

| Historical arm | Supported / 6 | Median |
|---|---:|---:|
| BM25 | 4 | 2.98 s |
| Dense | 5 | 2.67 s |
| Hybrid | 5 | 2.95 s |
| Hybrid + lexical reranking | 3 | 2.20 s |

This run and the [historical hash/fake control](../docs/heldout-offline.md) describe different experiments. Preserve both. The earlier live upstream revision and resolved model digests were unrecorded. The corrected run below passed before this planning review. Neither sample establishes an advantage across dbt documentation.

### Earlier offline preflight

| Check | Result |
| --- | --- |
| Pinned source for the targeted check | dbt docs `46d8d465c12b0a14413b755dca41e57e0f78f4d5`. Fetched the four labeled source pages and all three directly imported snippets from this revision. Published them with `scripts.publish_corpus` to an isolated directory |
| Code and data | Baseline command ran at `9e65a19`, whose application files match merged main at `73decdc`. Subset corpus SHA-256 `9248ec36385d6c5258db4749c27d7f9f76b031cea116972f57de797becb7bfa4`. Dataset SHA-256 `68d3526b161582cdf9aed318bbfc895faab41666f2fae76a6e5963f12592b2ff` |
| Deterministic check | Ran `eval.compare --offline --corpus <subset-corpus> --dataset eval/heldout.jsonl --workdir <scratch-index> --out <report>`. All four retrieval arms parsed, indexed, packed and cited the predicate rule. Hybrid packed all six labeled spans |
| Regression checks | `.venv/bin/pytest tests/test_comparison.py tests/test_ingestion.py tests/test_retrieval.py` passed 45 tests. `.venv/bin/ruff check app eval scripts tests` passed |
| Full pinned corpus | Initially blocked in the agent shell. `scripts/fetch_corpus.sh` could not resolve `github.com` |
| Real model run | Initially blocked in the agent shell. Local Ollama requests to `127.0.0.1:11434` failed with `Operation not permitted`. No new answer or latency measurements |

The local offline report is saved as `eval/reports/comparison-m0-subset-offline.json`. This small corpus establishes that the snippet fix reaches generation on the labeled sources. It omits the competing passages from the full corpus. The full run below supersedes the earlier access blockers.

### Full Ollama baseline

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
- **Follow-up.** M3 should track the six unresolved snippet references outside the labeled set. Three use escaped paths to files present in the snapshot. Three reference files absent from its snippet directory. Keep the eight questions as regression cases and use a broader validation set before changing retrieval defaults.

### Planning audit repeat

Repeated the comparison on `e8a8f91`, using a scratch copy of the M0 corpus and archive. Corpus, dataset and archive SHA-256 matched the earlier pinned run. Archive digest `54a3409c9582ee8e46a3280a032e4545daedd93706eda32080b82436ce04866b`. Python 3.12.13 and Ollama 0.40.18, with both installed local model digests and quantizations confirmed against the earlier run manifest. Effective Settings enabled Hybrid, disabled lexical reranking by default, used 20 candidates per branch, 20 for reranking, final five, RRF k=60, structure chunking at 1,800/120/200 max/min/overlap characters, grounded mode, 12,000 input budget, 4,096 output allowance and one repair. The comparison rotated arm order beginning with Hybrid, unlike the earlier corrected run.

| Arm | Supported / 6 | Incorrect | Unsupported | Missed | Appropriate abstentions / 2 | Median |
|---|---:|---:|---:|---:|---:|---:|
| Hybrid | 6 | 0 | 0 | 0 | 2 | 2.96 s |
| Dense | 6 | 0 | 0 | 0 | 2 | 2.67 s |
| BM25 | 5 | 1 | 0 | 0 | 2 | 2.68 s |
| Hybrid + lexical reranking | 3 | 0 | 2 | 1 | 2 | 2.62 s |

All four arms cited the predicate rule. All six gold-context answers were supported. There were zero execution errors. Identical replies and cited excerpts retained their historical reviews. Changed replies were checked against their rubric and citations. Dense qualified its freshness answer more clearly in this repeat. BM25 again supplied a table selector for the whole-source request. The lexical run again missed freshness and overgeneralized on backfill and clean. The first Hybrid request took 8.28 s. Model load was outside experimental control in this repeat and results provide no comparative latency conclusion.

Ran `.venv/bin/python -m eval.compare --corpus <scratch-corpus> --dataset eval/heldout.jsonl --workdir <scratch-index> --out <scratch-report>` and rendered the reviewed JSON with `--render`. Machine-local raw and reviewed reports are under `data/comparison/modernization-audit/`. Backend checks passed 266 tests, `make test-ui` passed 12 tests plus type and format checks, and the isolated deterministic CI smoke hit@5 threshold passed. No hosted inference or new candidate was run.

## Relevant existing files and contracts

[Comparison](../eval/compare.py) supplies the four arms, ranked and packed evidence, and gold-context controls. [Evaluation settings](../eval/run_eval.py) pin the offline hash/fake control. [Local launch](../scripts/run_local.py), [corpus fetch](../scripts/fetch_corpus.sh), [baseline runbook](../docs/development.md#rerun-the-corrected-corpus-baseline), and [historical questions](../eval/heldout.jsonl) establish normal entry points.

## Dependencies and prerequisites

Use the repository Python environment and an isolated, pinned corpus and index. Local Ollama with both resolved models is required for a live repeat. Keep raw and reviewed reports in separate files. The execution commit and application-equivalent commit may differ and must both be recorded where relevant.

## Mandatory actions

D01 verifies the audit and comparison using existing code. Confirm corpus revision and digest, dataset and archive digests, code commit, provider/runtime and model identities, dimensions, quantization, chunking, candidate depths, prompt, context/output limits, repair count and timing state. Keep D02 implementation in M2.

## Mandatory experiments

No candidate experiment belongs in M0. D01 repeats the same four controls when the environment permits, with the same corpus and generator and separately recorded order and warm-up state.

## Components to preserve

D05–D09 and D13–D14 preserve current algorithms, model paths and generation settings. D18–D20 preserve index safety, the CLI, CI and runtime workflows.

## Conditional actions and activation criteria

Use the deterministic full or source-subset control if pinned live inference is unavailable. Record any missing model, digest, corpus or hardware evidence and the impact on comparability under D01. A subset can verify propagation, while full-corpus ranking requires the full corpus.

## Explicit non-actions

Keep serving defaults and model selection fixed. No provider migration, training, production index rebuild or tags belong in this milestone (D13, D18, D44–D46, D52, D57).

## Current-to-target replacement mapping

| Current | Target | ID |
|---|---|---|
| Historical and corrected reports | Immutable reference records with local artifact locations and reproduction commands | D01 |
| Existing settings and manifests | Inspect in M0. Extend reproducible capture in M2 | D02 |

## Proposed implementation sequence

1. Record the source checkout, applicable instructions and existing tests.
2. Locate prior manifests and check the pinned corpus, index and available models. Confirm local settings explicitly, including the serving Hybrid flag.
3. Run offline contract checks and the four live arms on an isolated index when available. Run gold context and review each answer against the cited passages and rubric.
4. Save the command, raw and reviewed artifacts, and the discrepancies or blockers. Carry remaining coverage issues to M3.

## Tests and evaluation methodology

Follow the [baseline runbook](../docs/development.md#rerun-the-corrected-corpus-baseline). Check `test_comparison.py`, `test_ingestion.py`, and `test_retrieval.py`. Confirm that all required predicate evidence survives parsing, indexing, candidates, final ranks, packing and citation. Treat model errors as separate outcomes. Report individual slow calls where identifiable and the median with denominators.

## Acceptance criteria

The historical baseline is preserved and the corrected four-arm report shows the predicate rule reaching the serving answer with a valid citation. The full corrected run met this gate. A later repeat that is blocked leaves that repeat unverified and keeps its artifacts separate (D01). M2 records and resolves any pinning gaps (D02).

## Compatibility and security requirements

Use scratch directories, local Ollama or offline fakes. Hosted inference requires explicit authorization. Preserve settings, historical JSONL and output formats, and keep logs and raw model records out of Git (D13, D18–D20).

## Rollback strategy

Retain the prior corpus, index and reports. Discard only the scratch run if the repeat is invalid. No deployment state changes occur (D01, D18).

## Required completion report

Give commands, code/corpus/dataset/index/model identity, comparable settings, four reviewed outcomes and gold-context outcomes, representative misses, runtime and timing caveats, artifact paths, blocked checks and next eligible milestone (D01).
