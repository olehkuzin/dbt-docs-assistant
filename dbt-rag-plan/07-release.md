# M6 — Final integration and release evaluation

## Objective

Freeze the selected pipeline, confirm quality and operational compatibility, and leave an explicit release and rollback record (D16).

## Current repository state

The repository has locked Python/npm installation, an installed CLI, React asset build, Docker/Compose and deterministic CI. CI includes mock-backed tests, offline smoke, dependency auditing, wheel and Docker checks, and a separately provisioned live Qdrant job. The frozen modernization candidate completed operational checks and one protected comparison. Its independent answer quality gate remains open.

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

## Candidate freeze

The release candidate is the application and locked dependencies at `e4e86d2`. This freeze adds documentation to that code. Selected serving behavior is grounded, citation-validated Hybrid with equal-weight RRF at `k=60`, 20 candidates per branch, 20 candidates for the lexical control, and five final chunks. Run four distinct arms. The selected Hybrid arm is already a control. Neural scoring and semantic enforcement remain experimental under D25 and D24. The whole-block UTF-8 packer and all repairs share a 12,000-byte input budget. The generation output limit is 4,096 tokens, with one repair allowed. Strict recovery reserves up to 1,024 output tokens. Comparison uses `PYTHONHASHSEED=0`, round-robin arms starting at Hybrid, Ollama temperature zero, and thinking disabled. The provider has no pinned decoding seed.

| Frozen artifact | Identity |
|---|---|
| dbt source | Revision `46d8d465c12b0a14413b755dca41e57e0f78f4d5`, corpus SHA-256 `274ce96ff10c9bae3f6447c4c04429b9249ae623e7afa26cf040757751b1a4b0` |
| Audited local index | Generation `61a4ad6781a84678915aac45e96a883f`, SHA-256 `0b7e615ac5ccfd5a3a5d8329d5a26f6a8662053f456ebcd5e153e35a41a91fd4`, ingestion fingerprint `bdcbebeb90a2b096cc34191d0f68dfb0ef7d2bc52b45293e2bf98a13cb4a9ebe` |
| Local models | Ollama 0.40.18, chat `qwen3.6:latest` digest `07d35212591fc27746f0a317c975a6d68754fb38e9053d82e25f06057af28522`, embeddings `qwen3-embedding:0.6b` digest `ac6da0dfba84a81fdbfbaf330198c33cd77c4cdfc53e8bc50eb581914a15621d`, 1,024 dimensions |
| Development and validation | SHA-256 `162f02f2216d6870600a946c6e9b9f6fbaa79d406f91c506fc37b712fd9b13b7` and `9ac6d1d76f6ce055111b0fb98f33a16434b4aa16e65658bede58e0f06faee426` |
| Custodian handoff | M2 protected test SHA-256 `0efdb0f9e6075f2b76b51fbeb9a09306e341afe84c747c33af70d08e35cfb022` |

Preflight repeated both known M4 validation failures on the exact candidate archive. Hybrid returned a provider error for `project-configs-asset-paths` and `generation_failed` with `citation_uncovered` for `manifest-run-results`. Results reproduced the M4 behavior on the same development-independent validation cases. Preserve those statuses in the baseline and count execution failures separately from abstention. The selected pipeline retains the incumbent under the approved gates. A critical regression in final evaluation or any reproducible failure increase triggers a hold. The protected split is for one round with no tuning on those cases. Keep question-level outputs, exact responses and blinded review material in the private handoff area.

## Release checks

The candidate passed its M3 ingestion audit at the frozen checksum. The audit covered all 83 release evidence spans, 1,212 discovered pages and 14,220 archived chunks. The three known missing upstream snippets stayed documented and outside the release evidence pack.

| Check | Command or exercise | Observed result |
|---|---|---|
| Backend and lint | `make lint`, `make typecheck`, `.venv/bin/ruff format --check .`, `.venv/bin/pytest -o addopts= -q` | 308 backend tests passed. Ruff, typing and format passed. Existing fault-injection fixtures exercised model failures, lock contention, incompatible readers, provenance and nonfatal trace persistence. |
| Offline smoke | `.venv/bin/python -m eval.run_eval --corpus eval/smoke_corpus --dataset eval/smoke_dataset.jsonl --min-hit 0.5` with a temporary work directory | Hit@5 was 1.0 in all six configurations. |
| Frontend | `make test-ui`, `make build-ui`, `npm --prefix web run audit` | 12 tests, TypeScript, formatting and production assets passed. The audit reported zero known vulnerabilities. |
| Locked wheel and dependency audit | `uv build --wheel`, `uv pip install --constraint` using `uv export --locked`, `rag-ingest --help` and package imports from outside the checkout; `uvx pip-audit` using the locked requirements | Installed CLI and app/eval imports passed. The audit reported zero known Python vulnerabilities. |
| Docker and Compose | `docker build -t rag-service:m6-candidate .`, `docker compose config --quiet`, network-disabled TestClient smoke inside the built image | Build and Compose validation passed. The smoke served `/app/`, exercised nonready and ready states and verified both API mounts, query/admin separation and cited answers. |
| Live storage contract | `python -m scripts.check_qdrant` against a disposable Qdrant 1.20.2 container | Staging, old readers, query API and reload passed. |
| Readiness and diagnostics | Local `/ready` and `/health` on deliberately missing model and index; container query and administrative trace checks | Readiness 503 with liveness 200 in both fault cases. Default traces redacted question and answer, excluded from query credentials, and recorded trace IDs, scored/packed diagnostics and nullable cost. |

No dependency additions or lockfile changes were required for this candidate. Docker and the installed-wheel check used the existing locks. Hosted inference and production activation are outside this release check.

## Frozen final round

The custodian digest matched. The comparison manifest recorded clean commit `e34a68db5a76f5612dd4420fc1f582a4cc8e135c`, the frozen archive generation above, and both Ollama models already warm. The single round completed 100 arm trials on 25 protected questions across 24 groups. All 30 gold evidence spans were present in the index. The evaluator returned exit 1 for the recorded execution failures and wrote the complete report. The 22 gold-context trials returned answers.

| Arm | Ranked hit@5 / 22 | Recall@5 | Complete evidence packed | Answered | Appropriate abstentions / 3 | False abstentions / 22 | Execution failures | Trial p50 / p95 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Hybrid, selected | 19 | 0.795 | 16 / 22 | 20 | 3 | 1 | 1 | 3.01 / 5.88 s |
| BM25 | 15 | 0.636 | 13 / 21 | 18 | 3 | 3 | 1 | 3.26 / 5.09 s |
| Dense | 17 | 0.750 | 16 / 22 | 19 | 3 | 2 | 1 | 2.80 / 5.38 s |
| Hybrid + lexical | 10 | 0.409 | 8 / 22 | 16 | 3 | 6 | 0 | 2.84 / 5.02 s |

BM25 lacked a packing observation on its provider-error trial. The Hybrid and Dense failures were `citation_uncovered` with labeled evidence already ranked and packed. Hybrid's other answerable miss is recorded separately as an abstention. No trial produced an answer on an unanswerable question. The grouped 95% intervals for differences in hit@5 versus Hybrid were [−33.3, −4.5] percentage points for BM25, [−31.8, +13.6] for Dense and [−63.6, −17.4] for lexical reranking. These are retrieval intervals. Graded nDCG and the primary supported-answer intervals are unavailable. The private report records per-question failures and metrics by category.

Hybrid recorded 34,462 input and 3,057 output tokens. The largest completed initial prompt across the four arms was 9,949 bytes. Comparison-process peak RSS was 351,174,656 bytes. Accelerator peak memory and monetary cost are unavailable. Timings cover in-process trials with this warm local runtime.

The private release directory contains `final.json`, `final.md`, `operational-summary.json`, and the 95-entry `answer-review.json` blinded packet with a separate mapping file. Independent answers remain pending. The 73 answered arm trials and 22 answered gold trials have zero reviewed verdicts in the release report. Answered status establishes that text and citations were returned. Correctness, completeness, faithfulness and the supported-answer promotion criteria remain open.

## Rollback rehearsal and disposition

The scratch candidate returned `/api/ready` 200 with 14,220 chunks and produced a cited predicate answer through its normal API. After closing that service, the drill atomically switched the scratch `current` link to the saved M0 archive. The detached `e8a8f91` worktree then returned readiness 200 with 14,214 chunks and produced a cited predicate answer. Both traces were redacted and the post-drill archive digests matched their original values. The previous checkpoint is the M0 code and pinned model pair with `data/comparison/m0.osAnoi/corpus` and `data/comparison/m0.osAnoi/index/ollama`, generation `5c3b1b7b0daa4a74a3a44160dcf79011`, archive SHA-256 `54a3409c9582ee8e46a3280a032e4545daedd93706eda32080b82436ce04866b`. Restore those as a set using the [rollback steps](../docs/development.md#restore-a-previous-release).

**HOLD after M6.1.** Operational checks and the rollback rehearsal passed. M6.1 verified the 95-entry packet, prepared the private blinded reviewer bundle and documented the 15 protected failures and three validation-control failures. An eligible human reviewer remains unavailable, with 0 of 95 verdicts finalized. The observed Hybrid citation and provider failures require a reliability disposition alongside the quality gates. The [M6.1 quality review](07a-quality-review.md) records the evidence, pending metrics and remediation criteria.

Review the frozen outputs before reconsidering D16. Any change to evaluated behavior based on results from this protected round requires a fresh protected split for the next release evaluation. D24, D25 and D64 candidates retain their existing dispositions. The comparison and rollback took place in scratch.
