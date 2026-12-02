# Optional work — Measured triggers and exclusions

## Objective

Address failures that remain after the core milestones using the smallest attributable experiment. The [decision register](00-decisions.md) assigns each technique its status.

## Current repository state

Fixed BM25, Dense, Hybrid and lexical comparison arms exist alongside structure-aware chunking, heading enrichment, exact dedup, ranked byte packing and two storage adapters. M4 and M5 define separate required trials for reranking and verification. The optional experiments below require their own evidence.

## Relevant existing files and contracts

[Ingestion](../app/ingestion/), [retrieval](../app/retrieval/), [providers](../app/providers.py), [generation](../app/generation/generator.py), [comparison harness](../eval/compare.py) and the [target structure](02a-target-structure.md).

## Dependencies and prerequisites

Use the owning milestone's safe baseline, M2 validation metrics and M3 corpus audit. Establish that evidence exists and localize the failure before adding a retry, filter or ranking strategy. Document activation and review under the applicable decision. Validation and final test splits remain independent.

## Mandatory actions

An activated action needs a recorded failure slice, causal hypothesis, one changed variable, pinned control, validation dataset, performance cap, adoption threshold, security review and rollback (D03, D18–D19, D21). Publish negative and inconclusive results.

## Mandatory experiments

None in this optional module. D10 and D15 are mandatory experiments owned by M4 and M5 and retain their distinct serving promotion gates.

## Components to preserve

Freeze all unaffected settings, model/index identity, prompts and budgets. Preserve four controls, citation mapping, both provider paths, auth, storage guarantees and current workbench (D05–D09, D13–D14, D18–D20).

## Conditional actions and activation criteria

Each row requires the [M2 shared promotion gate](03-evaluation.md#shared-promotion-gate) for a serving change, plus its own evidence below. Freeze numerical budgets before validation. Prioritize simpler controls on development. Size/batch choices and actual cost must be reported for each experiment.

| ID / action | Failure trigger and hypothesis | Minimal experiment and required evidence | Cost, adopt or reject |
|---|---|---|---|
| D23 Structural extraction | A specific module repeatedly blocks isolated changes or direct tests | Move one named responsibility with before/after fixtures and inventory callers | Review and migration time. Require exact parity and ownership benefit. Reject cosmetic moves |
| D26 Tokenizer-aware budget | Measured byte underutilization loses needed evidence, or template/repair overflow occurs | Compare the byte control with one pinned tokenizer/template on exact prompts. Check provider counts and evidence added | Tokenization overhead and per-model drift. Adopt with safe budgets and improved evidence retention. Reject unsupported templates |
| D27 Parent-child expansion | Required rule and qualification live in distinct nearby chunks | Add one adjacent heading/parent window under the same budget. Test initial 150–350 child and 600–1,500 parent token hypotheses only on development | More context and potential reindex. Require more complete packed sets with exact origins. Reject repeated or wrong-scope evidence |
| D28 Alternative chunking | Repeated required-span losses occur during splitting or quality checks | Compare current structure mode, existing fixed control and one minimal boundary/overlap change | Separate index/time. Require coverage and answer gains, exact offsets and whole code. Reject stable baseline regressions |
| D29 Contextual enrichment | Identical vocabulary in different headings/versions produces repeated wrong-context ranking | Add one source-derived metadata field, hold the evidence text fixed and compare | Larger indexing/scoring inputs and possible reindex. Adopt improved right-scope retrieval. Reject invented prefixes or source attribution drift |
| D30 Semantic deduplication | Near-identical passages occupy budget needed for diverse evidence | Apply one conservative similarity threshold within same scope/version, preserving provenance and exact dedup control | Similarity work and false merges. Require redundancy reduction and unchanged required-span coverage. Reject version, adapter or scope collapse |
| D31 Query classification | Stable documented error slices would benefit from different downstream policies | Label groups and compare a lightweight deterministic classifier with a fixed policy and oracle labels | Labeling/CPU cost. Require enough precision and coverage for explicit downstream use. Reject category ambiguity or low downstream ceiling |
| D32 Adaptive routing | Reviewed query groups favor different arms and D31 identifies them reliably | Route between two existing arms and compare fixed arms, oracle routing and actual routing | Additional routing latency and errors. Adopt gains including misroutes. Reject fragile category advantage |
| D33 Weighted RRF | Recurrent candidate loss where one branch consistently supplies correct evidence | Try a small fixed weight grid with branch depth unchanged and equal-weight RRF control | Low scoring cost, increased tuning risk. Require stable paired slice gains. Reject one-off or overfit weighting |
| D34 Multi-query | Paraphrases find evidence the original wording repeatedly misses | Add one constrained rewrite, keep original query and identifiers, fuse candidates and compare | Extra generation/embedding/search. Require relevant evidence and answer gain under a fixed call budget. Reject drift and duplicates |
| D35 Query decomposition | Separable multi-hop questions miss required evidence subsets with one query | Generate or deterministically derive up to two scoped subqueries and keep the original | Additional calls and scope drift. Require complete evidence sets and supported synthesis. Reject redundant or conflated subqueries |
| D36 HyDE | Persistent semantic mismatch after direct query and simpler rewrite controls | Use one hypothetical passage as an additional retrieval signal. Compare with direct embedding and a single rewrite | Generator/embedding latency and hallucinated cues. Require relevance and end-to-end benefit. Keep hypothetical text out of evidence. Reject query drift |
| D37 Corrective retrieval | Trace shows recurring insufficient evidence recoverable under the same corpus | Retry once initially, max two extra attempts only after further proof, within a preregistered deadline and token cap. Preserve query and identifiers | Extra calls, tail latency and failure exposure. Require recovered valid answers with stable false abstention and error rate. Reject absent-source recovery claims |
| D38 Adaptive retrieval depth | Many misses are just beyond a cutoff and most easy queries need less work | Compare fixed control with bounded branch depth or final Top-K under the same output budget. Test the stages independently | More search/packing and tail latency. Require complete evidence or cost gains. Reject noisy depth heuristics |
| D39 MMR | Ranked packed results repeat content and omit diverse required spans | Compare one MMR weight at fixed byte budget and exact source mapping | Similarity compute and exact-match loss. Require more complete support and preserved high-value identifiers |
| D40 Larger embeddings | Dense candidate recall stays low after coverage and representation checks | Index one larger revision with comparable generator, chunking and search. Record runtime, dimensions and archive size | Embedding build/storage and serving cost. Adopt domain benefit within resource caps. Reject leaderboard-only advantage |
| D41 Alternative embedding family | A consistent language/code/technical domain slice underperforms with current embeddings | Choose one compatible licensed family, pin/query-format/runtime, build isolated archive and benchmark comparable arms | Reindex, memory, dimension and compatibility costs. Adopt measured domain and end-to-end gain. Reject unsupported hardware or no domain benefit |
| D59 Store tuning | Observed storage, filtering, throughput or concurrency bottleneck | Compare local vs existing Qdrant, or one adapter change, with identical generation and known load | Remote IO/operating work. Require scale benefit with archive/snapshot parity. Reject speculative cache or DB migration |
| D60 Exact identifier boost | D11 shows recurring losses for flags, underscores or dotted identifiers | Compare one tokenizer defect fix or one bounded identifier boost against fixed BM25/Hybrid | Minor compute and relevance trade-off. Require exact-match gains without broader ranking regression |
| D61 Metadata filtering | Wrong version/adapter/scope ranks above matching evidence and reliable labels exist | Apply one explicit version/scope filter before branch cutoffs and compare no filter | Metadata maintenance and false exclusion. Require fewer wrong-scope hits and stable alternative-set recall |
| D62 Benchmark growth | Current intervals or class counts cannot support a decision | Add independent groups toward 300+ and repeat review/leakage checks. Re-freeze labels | Review and runtime cost. Adopt enough data to measure targeted slices. Reject cosmetic growth or duplicated groups |

D24, D25 and D64 are serving promotion decisions owned by M4–M6. Use their module-specific evidence. They are separate from exploratory optional work.

## Explicit non-actions

D42–D58 defer ColBERT/late interaction, SPLADE/learned sparse, embedding/reranker/generator training, hard-negative mining, Graph RAG, private artifacts and lineage, warehouse access, autonomous dbt execution, multi-agent workflows, Kubernetes, microservices, new database/cache migrations, workbench replacement, mandatory cloud migration and complete rewrite. Separate scope and authorization are required to revisit them.

## Current-to-target replacement mapping

Keep the incumbent. Map a single candidate onto the existing ingestion, retrieval, context or evaluation owner in the [target structure](02a-target-structure.md). Use the table above for the ID and the role of the changed variable. Adopt only after the recorded gate.

## Proposed implementation sequence

1. Localize the failure with D21 diagnostics and required source coverage.
2. Confirm and document the trigger, control, device budget and acceptance criteria.
3. Implement a bounded experiment and deterministic fixtures. Evaluate on development and validation and record disposition.
4. Hand off a promoted configuration to M6. Leave rejected candidates disabled or remove their isolated code/artifacts.

## Tests and evaluation methodology

Use the smallest affected contract fixtures plus reproducibility and [M2 paired metrics](03-evaluation.md#tests-and-evaluation-methodology). Compare controlled per-query evidence and answers. Record impact on latency, token and memory budgets. Negative findings must be reviewable.

## Acceptance criteria

A closure records an inactive trigger, rejection, blocker or substantiated promotion. Adoption requires the table's specific evidence and unchanged critical guarantees. An inconclusive result leaves the incumbent intact.

## Compatibility and security requirements

Keep docs-only scope, existing clients, credentials, readiness and source guarantees. Treat rewrites and hypothetical passages as retrieval signals. Keep experiment indexes isolated and use a pinned provider/model. Hosted calls require separate authorization (D13, D18–D20).

## Rollback strategy

Disable candidate inputs and restore previous configuration and index generation. Revert mechanical extraction independently. Retain reports and the frozen prior baseline (D16, D18, D23).

## Required completion report

Record ID, trigger evidence, preregistered hypothesis/budgets, provenance, scope, commands, test and paired results, impact, decision, open questions and rollback.
