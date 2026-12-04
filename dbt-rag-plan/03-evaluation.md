# M2 — Evaluation framework and benchmark expansion

## Objective

Extend the existing evaluation path to compare retrieval, evidence and answers on a reproducible, reviewed benchmark. Make loss attribution and promotion decisions auditable (D02, D03, D21).

## Current repository state

[`eval.run_eval`](../eval/run_eval.py) implements deterministic hash/fake variants, document-level retrieval metrics, lexical answer proxies, errors and a CI quality threshold. [`eval.compare`](../eval/compare.py) runs four paired arms, rotates their order, traces a flat path/quote list through candidates, ranks, packing and citations, and provides a gold-context control. It currently infers answerability from the presence of evidence and accepts a two-boolean manual review. Its live path reads settings outside the pinned offline factory. It records whole-trial time and some config fields. It lacks general alternative evidence sets, claim review and sufficient stage-level accounting.

## Relevant existing files and contracts

[Eight regression questions](../eval/heldout.jsonl), [original 19](../eval/dataset.jsonl), [two CI smoke cases](../eval/smoke_dataset.jsonl), [historical offline report](../docs/heldout-offline.md), [M0 live results](01-baseline.md) and [eval instructions](../eval/AGENTS.md). `--offline`, `--dataset`, `--render`, `--min-hit` and existing JSON/Markdown report consumers remain supported where they exist today. The workbench reads the aggregate offline `run_eval` format.

## Dependencies and prerequisites

Use M0 artifacts and M1 contracts. Select a pinned source revision and define review access. M2 can author labels from source before M3 covers the candidate index. Cross-reference corpus holes for M3 and prevent them from being mislabeled as unanswerable or used as ranking failures.

## Mandatory actions

- **D02** Extend comparison metadata with a versioned run manifest. Record code and dirty state, commands, corpus revision and digest including snippets, archive digest and fingerprint, split and rubric digests, provider/runtime and artifact details, model revisions or resolved digests, tokenizer/quantization and embedding dimension, chunk and ranking settings, prompt digest, template, seeded order and decoding settings where supported, budgets, hardware, sampling and warm/cold state. Keep secrets out. Reject effective configuration or identity drift when claiming a reproduction. Report unresolved identities explicitly and disallow a pinned reproduction claim while they remain unresolved.
- **D03** Add a typed loader and annotations in `eval/benchmark.py`, using `compare.py` for execution. Keep `answerability` independent from evidence and include question ID, group ID, class tags, language, review status, expected version/adapter/project scope, required atomic claims, forbidden or misleading claims and evidence alternatives. A requirement can be supported by any complete acceptable set. Every member of a chosen set is required. Cite source revision, relative path, heading and quote with cleaned offsets when available, plus snippet origin when applicable. Retain original source text and stable identifiers independently of chunk IDs. Keep legacy inputs and reports usable and version additive fields.
- **D03** Target 100 independently reviewed questions, allowing a 90–110 range and roughly 50/25/25 development, validation and held-out by group. Include factual, config precedence, semantic/paraphrase, multi-hop, version/adapter-specific, misleading-premise, scope-sensitive, out-of-domain and private-data cases. Include multilingual samples. Review each question and gold claim/evidence independently of the author and adjudicate disagreements. Establish slice counts before freeze. Group paraphrases, templates, near-duplicate rubrics and shared evidence facts before splitting. Audit overlap against the three legacy sets and exclude leaked groups from new held-out evaluation. A custodian freezes held-out data and digests before tuning. Development creates candidates, validation tunes them, and held-out is opened for one frozen release round. Any subsequent retuning requires a fresh final split or an explicitly exploratory report.
- **D21** Extend stage records along the existing path. Capture source/parsed/indexed presence, branch ranks and scores, pre/post-fusion order, exact rerank pool and ranked cutoff, packed and cited IDs, stage durations and call counts, errors and fallbacks. On M2 add the report fields and available measurements. M4 and M5 populate concrete stage data. Record tokens where returned and peak process/accelerator memory, compute/runtime details and index size where measurable. Keep unknown data nullable. Distinguish algorithm timings from HTTP, indexing and human review.

## Mandatory experiments

No new model in M2. D03 validates the expanded harness on a deterministic legacy run and a small set with multi-span alternatives, ambiguous scope, errors and private questions. Repeat the four comparable controls on the audited corpus in M4. Keep gold-context calls as diagnostics with the same generation policy and packing budget.

## Components to preserve

Keep the historical eight cases and both earlier live results, the offline report, original benchmark and CI smoke fixture (D01, D03). Keep fixed arms, error exits, normal review/rendering, wheel imports and deterministic offline defaults (D06–D09, D13–D14, D20).

## Conditional actions and activation criteria

D62 expands to roughly 300 or more questions if validation intervals are inconclusive, slice denominators are sparse or new scope needs coverage. Add grouped, newly reviewed cases before re-freeze. Any automated judge needs human calibration on blinded independent claim labels, inter-review agreement, disagreement adjudication and error reporting (D03, D15).

## Explicit non-actions

Keep serving independent of benchmark labels. No third evaluation runner, leaderboard claim, release tuning on the test split, hosted call without authorization, or use of hash/fake as live quality evidence (D02–D03, D13, D19).

## Current-to-target replacement mapping

| Current | Target | ID |
|---|---|---|
| Flat evidence list and boolean review | Legacy adapter plus typed benchmark, alternatives and atomic-claim rubric | D03 |
| Comparison hashes and partial effective settings | Versioned reproducibility manifest with drift checks | D02 |
| Trial latency, score and passage summaries | Additive stage and resource fields with explicit availability | D21 |
| Hash/fake variants and workbench report | Existing contracts preserved | D03, D20 |

## Proposed implementation sequence

1. Freeze legacy fixtures and expected render/error behavior. Add typed labels and legacy conversion. Treat each existing flat list as one all-required set.
2. Add source-span resolution and report schema. Test alternative evidence with the independently supporting `full_refresh` page and a question with two required spans.
3. Add manifest capture and validate exact effective comparability. Extend stage hooks without affecting ordering.
4. Collect, review and group benchmark cases and lock partitions. Apply a blinded review workflow to candidate answers and exact cited text.
5. Freeze metric formulas, operational budgets and promotion protocol. Hand off source holes to M3.

## Tests and evaluation methodology

- **Coverage and retrieval** Count discovered, parsed and indexed required spans. At branch, candidate union, rerank input, rank cutoff, pack and citation, report hit, recall, and complete acceptable-set rate at relevant depths including 5 and 20. Use unique evidence spans or deduplicated document IDs as specified by the metric. For alternatives report maximum coverage over admissible sets and whether any one set is complete. Report MRR for first relevant ranked result and nDCG where relevance grades and gains are defined. Attribute misses to the earliest applicable stage, keeping corpus gaps separate.
- **Answers** Keep independent correctness (material errors or scope mismatch), completeness (required claims recovered) and faithfulness (supported material claims / claims emitted). Report unsupported material claim rate, contradiction rate, citation precision (supportive links / links evaluated), citation completeness (material claims with supporting citations / material claims emitted), and fully correct, complete and supported answers / answerable questions. Incompleteness is still an error for the primary answer metric. Report denominators for omitted or unreviewable items.
- **Abstention and execution** Use genuine evidence-based abstentions among completed trials. Precision is appropriate abstentions / genuine abstentions and recall is appropriate abstentions / unanswerable queries. False abstention is genuine abstentions / answerable queries. Report `no_context`, `insufficient_context`, `generation_failed`, provider/execution errors, degraded fallbacks and unreviewed output separately. Required denominator includes errors for end-to-end success. Record zero denominators as unavailable.
- **Quality and cost controls** Pair by question on one corpus/index, generator, prompt, context budget, hardware and review policy unless that is the variable being tested. Seed or record order, rotate/interleave arms, separate warm/cold, and record queue/model load separately where possible. Record p50/p95 and raw slow calls for small n, tokens/calls, failures, peak memory and runtime cost. Report per-question and per-slice changes and paired 95% confidence intervals with resampling by question group where sample supports it. Keep uncertainty visible when n is too small.
- **Checks** Extend [comparison tests](../tests/test_comparison.py) and [metric tests](../tests/test_eval.py). Run legacy offline fixtures, render both schema generations and run the [CI smoke command](../docs/development.md#choose-the-right-check). Check evidence paths are confined to the pinned corpus and absent alternatives do not get credited.

### Shared promotion gate

Before validation tuning, pin baselines, one experimental variable, primary metric, critical slices, annotation/review policy and runtime budgets. Use fully correct, complete and supported answer rate as primary unless testing a purely operational change. For adoption require an improvement of at least 5 percentage points on the primary metric with a positive lower bound of its paired 95% interval, or at least 20% lower warm p95 with quality non-inferiority. For either path, the preregistered material-regression margin is 5 percentage points on correctness, completeness, faithfulness and false abstention, using the adverse interval bound when estimable. Require zero new critical regressions in the deterministic guardrail cases (private information, fabricated citations, wrong scope, provider-error masking). Report execution-failure deltas and reject an increase in reproducible failures. The module-specific resource and slice gates also apply. Budgets are proposed thresholds on the named evaluation device, to be frozen before tuning rather than revised after outcomes. An inconclusive interval, inadequate slice or unmeasured resource leaves the incumbent in place. M6 confirms the frozen candidate and all guardrails on final data.

## Acceptance criteria

Legacy inputs, reports, CLI and offline smoke remain usable. All new questions pass independent review and grouped leakage audit. Evidence resolves against the pinned source or has an explicit, reviewed disposition. A missing required source span blocks corpus promotion. Deterministic fixtures prove alternatives, joint evidence, denominators, missing metrics and error handling. Manifest, seed/order, interval method and per-slice metrics are reproducible (D02, D03, D21).

## Compatibility and security requirements

Use isolated indexes, pinned local models and deterministic fakes. Keep raw answers, exact prompts, protected held-out data and traces out of unapproved artifacts. Review any redacted production diagnostic before publication. Keep private questions unanswerable within the docs-only configuration and preserve the workbench aggregate report (D19–D20).

## Rollback strategy

Revert additive report/loader changes without replacing legacy data or runner interfaces. Store candidate reports separately with manifest schema version. Quarantine leaked splits from final evaluation and document fresh freeze (D02, D03, D21).

## Required completion report

Record manifest versions and checks, case counts by group and slice, coverage and leakage audit, independent reviewer agreement and adjudications, exact commands, metrics with denominators/uncertainty, pending live checks, freeze digests, rollback point and next milestone.

### M2 implementation checkpoint

D02 and the automated parts of D03 and D21 are implemented. The version 1 benchmark schema and version 1 run manifest are additive to the version 2 comparison report. The CLI keeps the historical four arms, review labels, raw report and renderer and adds source audit, blinded claim review and exact replay checks. D23 records the separation of manifest and shared metrics into evaluator modules in the [target structure](02a-target-structure.md#m2-evaluation-module-decision). No serving code, baseline dataset, package lock, or deployment behavior changed.

The [evaluation runbook](../eval/AGENTS.md#versioned-passage-benchmark) covers the workflow and required commands. A versioned gold control uses the first entirely resolved acceptable evidence set in label order. Retrieval and packed coverage count a set as complete only when all its spans appear. Pure retrieval metrics exclude questions with no complete indexed set and expose those misses separately. Group bootstrap intervals are reported for complete paired review data with at least eight independent groups. A recorded `no_context` is separate from evidence-based `insufficient_context` in the new metrics. Unavailable branch-level scores, split stage timings, fallback instrumentation and accelerator memory remain nullable pending the owning milestones.

| Draft split | Questions | Distinct groups | Source spans resolved and indexed on the pinned corpus | Independently approved |
|---|---:|---:|---:|---:|
| Development | 50 | 45 | 50/50 | 0 |
| Validation | 25 | 20 | 21/21 | 0 |
| Protected test | Pending custodian | — | — | — |

The question counts include five private-information cases and two out-of-domain cases. The source/index check used the full corrected `46d8d465c12b0a14413b755dca41e57e0f78f4d5` corpus with SHA-256 `274ce96ff10c9bae3f6447c4c04429b9249ae623e7afa26cf040757751b1a4b0`. The two draft digests are `c61e2abf76bf02fbd98e5a90594962c1d6bf4ffeb721bc0bf7ce0f305c39f6e4` and `1467c4931c5fcbbe505f6478f02f606f823b119b3603dd3cf3c575b069d0acaa`, respectively. These identify draft inputs and do not freeze either split. Source auditing found no unresolved draft spans or exact cross-split overlap. The development draft intentionally includes a historic `full_refresh` fact for the alternative-evidence check. A paraphrase and rubric overlap audit, independent reviewer agreement, and the final freeze remain pending.

Validation used the repository Ruff, strict mypy and offline pytest checks, the isolated CI smoke command, and `PYTHONHASHSEED=0 python -m eval.compare --offline` for the eight legacy questions and both draft splits on the full pinned corpus. The 332 arm trials completed with zero execution failures. The extractive stub answered all seven new unanswerable cases across all arms. This is a fixed control behavior and provides no evidence of live abstention quality. Independently reviewed answer metrics are pending. The historical reviewed JSON reproduced the renderer's original tables. Its hand-authored notes remain in the original artifact. Ollama identity capture was checked without live inference. Rollback reverts the M2 evaluator and draft label additions as a unit and leaves the historical runners and reports usable.

The committed evaluator at `d90a15c` passed 273 tests. A second offline run using `--replay` reproduced the manifest identity and every recorded retrieval, packed and citation stage ID for the eight historical questions. The run did not re-ingest the archive. Local raw reports and blinded answer review packets are in the ignored `data/comparison/m2-review.H5G7Yd/` directory.

### Independent Astra review

A separate Astra agent reviewed all 75 initial drafts against the pinned source. It passed 47 rows and flagged 28 for revision. Its findings included inaccurate version scope, required claims beyond the question, excerpts that omitted the setting or supporting rule, and three leakage risks. The author applied the corrections, moved the related private Snowflake prompts and custom path questions into their respective single splits, and narrowed the development excerpt that had disclosed a validation answer. The historic `full_refresh` overlap stays in development. All seven abstention cases require private or external information. Astra rechecked all 28 corrected rows and accepted them. Its two passes accepted all 75 revised drafts as AI review.

The revised drafts retain 50 development questions in 43 groups and 25 validation questions in 19 groups. The exact source audit passed, and the isolated offline comparison found all 55 development and 22 validation spans in the pinned index. The revised SHA-256 digests are `6931ec5de398cfaf091780d26c3e8361432b5b9901eec6129d260aea93e83bcf` and `50bfcdae1efb1910e2c34adab4c43368620fb7492639a086ea4ee58eb4a0a6be`, respectively. The per-question model review is in the ignored local report `data/comparison/m2-review.H5G7Yd/astra-label-review.md`. These remain draft digests.

### Review disposition and freeze

On 2026-12-04 the project owner accepted independent Astra review for M2 benchmark labels and chose a local protected handoff for the final test split. The reviewed development and validation inputs matched the exact draft digests above. The only post-review edits to those two sets recorded reviewer identity and approval. The approved labels passed the source and split audit with `--require-reviewed`. This is independent AI label review. The separate requirements for calibrating automated answer judges and evaluating live answers still apply.

| Approved split | Questions | Distinct groups | Indexed spans | SHA-256 |
|---|---:|---:|---:|---|
| Development | 50 | 43 | 55 | `162f02f2216d6870600a946c6e9b9f6fbaa79d406f91c506fc37b712fd9b13b7` |
| Validation | 25 | 19 | 22 | `9ac6d1d76f6ce055111b0fb98f33a16434b4aa16e65658bede58e0f06faee426` |
| Protected test | 25 | 24 | 30 | `0efdb0f9e6075f2b76b51fbeb9a09306e341afe84c747c33af70d08e35cfb022` |

A separate Astra author prepared the 25 test labels and an independent Astra session approved them after six revisions. The reviewer checked source support and overlap with the development, validation, and historical suites. The project owner holds the test file and its private review outside the repository. The test file is read-only and its digest is frozen. No QA inference or tuning used the test split.

The final source and grouping audit used `eval.compare --audit-datasets` with `--require-reviewed` across all three splits on the pinned corpus. All 100 labels and 107 evidence spans passed. An offline run on only the approved development and validation questions completed 300 arm trials with zero execution failures. The 273 backend tests, Ruff, strict mypy and the isolated offline smoke check passed. The freeze establishes benchmark readiness. Live retrieval and answer performance remain for the later comparisons.

**M2 complete.** M3 can use the development and validation evidence inventory to audit ingestion. Keep the final test split reserved for M6, after the pipeline is frozen. D21 stage instrumentation awaiting M4 and M5 stays explicitly unavailable.
