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
