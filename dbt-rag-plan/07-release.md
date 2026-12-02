# M6 — Final integration and release evaluation

## Objective

Freeze the selected pipeline, confirm quality and operational compatibility, and leave an explicit release and rollback record (D16).

## Current repository state

The repository has locked Python/npm installation, an installed CLI, React asset build, Docker/Compose and deterministic CI. CI includes mock-backed tests, offline smoke, dependency auditing, wheel and Docker checks, and a separately provisioned live Qdrant job. Existing serving metrics and the corrected-corpus baseline are available. No modernization release has been evaluated.

## Relevant existing files and contracts

[Workflow](../.github/workflows/ci.yml), [Make targets](../Makefile), [project and wheel configuration](../pyproject.toml), [Dockerfile](../Dockerfile), [Compose](../docker-compose.yml), [runbook](../docs/development.md), [provider migration](../docs/provider-migration.md), [API](../app/api/), [workbench](../web/), [four-arm comparison](../eval/compare.py) and [Qdrant probe](../scripts/check_qdrant.py).

## Dependencies and prerequisites

Use M0 controls, M1 contracts, M2 frozen benchmark and gates, M3 audited corpus/index, M4 and M5 dispositions. Fix any serving-critical regression before final evaluation. An experiment blocked by unavailable inference keeps its gate visibly open. Use the incumbent with review approval if the release contains only eligible changes and passes the same release checks. Keep pinned prior config, model and index set available.

## Mandatory actions

- **D16** Freeze commit, effective config, retrieval arm, prompt/packer/verifier, corpus, index, models, seeds and benchmark digests before accessing final labels. Run BM25, Dense, Hybrid, Hybrid + lexical and the selected pipeline paired on the frozen setup, deduplicating identical arms. Keep benchmark collection independent of selection. Report per-question and per-category metrics, uncertainty, costs, representative failures and explicit blocked gates.
- **D16, D18–D20, D22** Run offline tests, smoke, lint, formatting, types, frontend tests/build, wheel from outside checkout, and Docker checks with available tooling. Exercise the live Qdrant contract in a disposable namespace if the released path was affected. Record evidence or gating limitations. Exercise missing model/index, invalid configuration, malformed replies, timeouts, injection, concurrent readers and rollback. Validate configuration and index compatibility together.
- **D21** Verify added diagnostics capture bounded stage durations, scored/packed counts, usage, errors/fallbacks and trace IDs with default redaction and restricted access. Record nullable cost when unavailable. Confirm telemetry failure cannot break answers.
- **D16** Update operational docs and README results with actual measured setup, outcomes and caveats if changes affect them. Update the root architecture only to describe behavior implemented and shipped. Record any dependency or runtime additions and their lock/build impact. Include the exact path to switch back.

## Mandatory experiments

No new technique is introduced in M6. Run the frozen D10/D15 configurations if advanced for release and verify combined effects. The final split is for one evaluation round. If subsequent tuning is necessary, designate that final split as used and obtain a fresh protected test split (D03, D16, D24–D25, D64).

## Components to preserve

Keep the existing API/CLI, workbench, local/hosted providers, stores, deployment and CI. Failed operational checks stay visible. Preserve read-only recovery, locks, readiness without inference and authentication (D13–D14, D18–D20).

## Conditional actions and activation criteria

Promote candidates only through D24, D25 or D64 and frozen release gates. Candidate artifacts that fail or remain unverified stay inactive. Implement extra experiments only under their recorded decisions and rerun release evaluation using a fresh final split when required.

## Explicit non-actions

No silent default change, hosted inference without approval, migration to a new platform, schema change without a recorded compatibility plan, or claim of state-of-the-art performance (D13, D17, D19, D42–D58).

## Current-to-target replacement mapping

| Current | Target | ID |
|---|---|---|
| Existing CI and delivery | Same paths and offline defaults with verified new behavior | D20, D22 |
| Baseline and independent candidate reports | Frozen release record, controls and tested rollback | D16 |
| Existing trace and score report formats | Additive bounded diagnostics | D21 |

## Proposed implementation sequence

1. Confirm upstream gates, affected integration paths and rollback checkpoint.
2. Freeze selection and full run manifest, then have the custodian open final data for the recorded comparison.
3. Execute release checks and evaluate paired outcomes. Verify operability using a scratch installation/index and existing runtime controls.
4. Record ship, ship with incumbent, or hold. Document proven settings, evidence and rollback.

## Tests and evaluation methodology

Use the [repository verification commands](../AGENTS.md#checks-from-the-repository-root) and [M2 metrics and gates](03-evaluation.md#shared-promotion-gate). Include deterministic contract checks, frozen held-out and regression trials, health/readiness, fault injection, redaction and a rollback drill. Keep timing sample sizes, comparable warm/cold state and availability limits visible.

## Acceptance criteria

All critical compatibility/security checks pass. The candidate index passes M3 and activates without state mismatch. Claimed improvements meet the validation and frozen release gates, with no critical regression or reproducible failure increase. Release decisions document measurable costs and the fate of each experiment. With an inconclusive candidate, use the incumbent if the independently eligible changes pass. Otherwise hold (D16, D18–D22, D24–D25, D64).

## Compatibility and security requirements

Preserve auth, roles, private-data scope, API-visible statuses, source links, deterministic CI and default redaction. Avoid secret exposure. Hosted testing is separately authorized. Preserve OpenRouter support and the local-first path (D13–D14, D19–D20, D57).

## Rollback strategy

Restore the prior validated code, effective settings, provider/model, corpus and matching archive/Qdrant generation as a set. Drain readers before cleanup. Candidate flags can be disabled independently. Validate readiness and a cited smoke answer after rollback. Never point an incompatible embedder at the previous archive (D16, D18).

## Required completion report

List exact commands and observed results, split and manifest digests, frozen choices, per-arm metrics, outcomes, costs and errors, critical checks, blocked checks, rollback rehearsal and release decision.
