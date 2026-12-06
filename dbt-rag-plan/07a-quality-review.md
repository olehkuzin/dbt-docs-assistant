# M6.1 — Independent answer quality review and release decision

**D16 disposition: HOLD.** The frozen comparison and M6 operational checks are on record. The answer packet has **0 of 95 independent human verdicts**. Failure attribution found one protected execution failure in the selected Hybrid arm, a separate false abstention, and two recurring Hybrid execution failures on validation controls. Clearance requires the completed answer review and a release assessment of reliability against the existing gates. [M6 checks and rollback](07-release.md#release-checks) · [D16](00-decisions.md#decision-matrix)

## Frozen run identity

| Item | Verified identity or setting |
|---|---|
| Review checkout | Started from clean `main` at `8d6acd5b731f230928b14576b6c4b0234b9c7145`, confirmed against fetched `origin/main`. The diff from the measured revision contained documentation and ignore rules, with no application, evaluator, frontend or lockfile changes. |
| Measured revision | Clean `e34a68db5a76f5612dd4420fc1f582a4cc8e135c`; release behavior frozen at `e4e86d2`. |
| Protected test and rubric | 25 questions, 24 groups; 22 answerable questions in 21 groups and three unanswerable. Test SHA-256 `0efdb0f9e6075f2b76b51fbeb9a09306e341afe84c747c33af70d08e35cfb022`; rubric digest `a170c4e4d0e828c45c839aba45fd4ea988033d34f150bfcae193382943b200c1`. |
| Corpus and archive | dbt revision `46d8d465c12b0a14413b755dca41e57e0f78f4d5`, corpus SHA-256 `274ce96ff10c9bae3f6447c4c04429b9249ae623e7afa26cf040757751b1a4b0`; local index generation `61a4ad6781a84678915aac45e96a883f`, SHA-256 `0b7e615ac5ccfd5a3a5d8329d5a26f6a8662053f456ebcd5e153e35a41a91fd4`. |
| Prompt and runtime | Grounded prompt and one bounded repair, 12,000-byte rendered input budget and 4,096-token output limit. Prompt code SHA-256 `f070b96f6fb0632bf35fb0a722ec9670ab8f62aab1e1a72ae318ad1ae16b4c6e`. Ollama 0.40.18, both pinned models warm. Python 3.12.13 on macOS arm64, `PYTHONHASHSEED=0`, rotating arm order, temperature 0, thinking disabled, provider decoding seed unavailable. |
| Retrieval | Four distinct arms with five final chunks. Hybrid uses equal-weight RRF at `k=60`, 20 candidates per branch. The lexical control scores up to 20 fused candidates. Hybrid is the selected serving arm. |
| Raw report and blinded packet | Byte SHA-256 for `final.json` is `42cb3d86ace05d0ea061195f2ee7c8082b670ad137dd3a084d748d932f4b44e2`. Packet SHA-256 is `501dda8b6a630cbb6f9c8ac9d4133535acfe0839a403e8bed5668bc3fd8437f6`. The mapping's canonical report digest matches the raw JSON. |

The full frozen command, model digests, index fingerprint, corpus pin and operational check results are recorded in the release log and private manifest. The comparison completed all 100 arm trials and 22 gold-context trials and exited 1 for the recorded execution failures. M6.1 rehashed the protected dataset and archive, recomputed the rubric digest, validated the packet contents and coverage, and reanalyzed the recorded stages without rerunning inference. [Candidate freeze](07-release.md#candidate-freeze) · [Frozen round](07-release.md#frozen-final-round)

For M6.1, the private custodian audit ran with `PYTHONPATH=. .venv/bin/python "$handoff_dir/custodian/audit-frozen.py" "$handoff_dir"`. The post-review-preparation `shasum -c "$handoff_dir/custodian/frozen-sha256.txt"` matched all 11 listed artifacts. The targeted offline check `PYTEST_ADDOPTS= .venv/bin/pytest -o addopts= -q tests/test_comparison.py tests/test_eval.py` passed 37 tests. The release log supplies the original operational checks.

## Independent review status and handoff

The existing shuffled packet contains 73 served retrieval answers and 22 served gold-context answers. Each opaque key maps to exactly one recorded answered trial. Every packet entry was checked against its frozen question, scope, rubric, required and forbidden claims, served text and exact cited excerpts. An eligible human reviewer and a completed verdict file are unavailable for this checkpoint. Prior validation annotations and experimental verifier results do not supply the missing protected verdicts.

The private handoff is located by `data/comparison/m6-release/quality-review-handoff-dir`. Give the eligible reviewer only the `reviewer/` bundle, which contains the byte-identical packet, rubric instructions and a blank verdict template. Keep this report's arm counts, the private mapping, raw reports and failure ledger with the custodian during grading. Finalize all 95 keyed verdicts before mapping them to arms. Use the existing typed review format to judge material factual and scope errors, required claim completion, faithfulness and exact citation support, including valid alternative citations. Custodian instructions cover coverage checks, import to a separate report and the paired analysis. [Evaluation instructions](../eval/AGENTS.md) · [M2 rubric metrics](03-evaluation.md#tests-and-evaluation-methodology)

## Retrieval, answer outcomes and abstention

| Arm | Candidate hit@20 / 22 | Complete set at candidate@20 / 22 | Ranked hit@5 / 22 | Recall@5 | MRR@5 | Complete set packed | Answered / 22 | Appropriate abstentions / 3 | False abstentions / 22 | Execution failures / 25 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Hybrid | 22 | 20 | 19 | 0.795 | 0.590 | 16 / 22 | 20 | 3 | 1 | 1 |
| BM25 | 19 | 15 | 15 | 0.636 | 0.475 | 13 / 21 | 18 | 3 | 3 | 1 |
| Dense | 21 | 21 | 17 | 0.750 | 0.602 | 16 / 22 | 19 | 3 | 2 | 1 |
| Hybrid + lexical | 22 | 20 | 10 | 0.409 | 0.402 | 8 / 22 | 16 | 3 | 6 | 0 |

An evidence hit requires at least one labeled span. Completeness requires all spans in one admissible set. Candidate@20 limits the comparison to a common depth. The Hybrid union can extend beyond 20 and the lexical pool cannot. Graded nDCG is unavailable. BM25's provider-error trial has rank observations and lacks a packing observation. No arm yielded `no_context`, answered an unanswerable question, or used a scorer fallback. Abstention precision among actual abstentions was 3/4 for Hybrid, 3/6 for BM25, 3/5 for Dense and 3/9 for Hybrid + lexical. The three execution failures received zero abstention credit.

Hybrid had the most ranked hits and fewest false abstentions. Dense had one more complete set at candidate@20 than Hybrid, a slightly higher MRR@5 and the same packed complete-set count. BM25 avoided embedding calls and lost more labeled candidate evidence. The lexical arm began with the same fused order as Hybrid and lost ranked and packed evidence after the rerank pool. Its zero execution failures co-occurred with the most false abstentions. Reviewed answer quality is unavailable for every arm.

| Arm | Independent verdicts / answered | Fully correct, complete and supported | Correctness, completeness, faithfulness and citation support | Supported-answer gap versus gold |
|---|---:|---|---|---|
| Hybrid | 0 / 20 | Pending / 22 | Pending | Pending |
| BM25 | 0 / 18 | Pending / 22 | Pending | Pending |
| Dense | 0 / 19 | Pending / 22 | Pending | Pending |
| Hybrid + lexical | 0 / 16 | Pending / 22 | Pending | Pending |
| Gold context | 0 / 22 | Pending / 22 | Pending | Reference |

The raw evaluator summary serializes a zero supported count before review. With zero graded answers, that field cannot estimate quality. The final supported-answer denominator is all 22 answerable questions per arm, including execution failures and false abstentions. The material unsupported, contradicted and uncertain claim rates and the scope-error breakdown also require verdicts. [Metric definitions](../eval/metrics.py) · [M2 promotion criteria](03-evaluation.md#shared-promotion-gate)

## Gold-context control

The control supplied the first fully parsed labeled evidence set to the same grounded generator and packer, bypassing live retrieval. It produced 22 answers on 22 answerable questions, with zero recorded errors or abstentions and 8,348 input and 2,063 output tokens across 22 usage records. The artifact has no gold-context latency, generation-attempt counts or packing trace. The control was exercised only on answerable questions.

Compared with the control, the answer-count deficits were 2/22 for Hybrid, 4/22 for BM25, 3/22 for Dense and 6/22 for Hybrid + lexical. They equal the sum of each arm's false abstentions and execution failures. The gold outputs for every affected question still require human review. Reviewed gold successes can support attribution to missing retrieval evidence where the arm lost an admissible set. Differences with a complete packed set can implicate surrounding context or generation, and reviewed failures in both conditions can expose generation, citation or rubric issues. The control changes evidence composition and size together, so comparisons alone cannot isolate every cause. [Gold trial implementation](../eval/compare.py)

## Execution and resource consumption

| Arm | Trial p50 / p95 / max (s) | Retrieval p50 / p95 (ms) | Embedding calls | Generation calls recorded | Reranker calls | Input / output tokens |
|---|---:|---:|---:|---:|---:|---:|
| Hybrid | 3.007 / 5.878 / 12.366 | 74.2 / 88.1 | 25 | 26 | 0 | 34,462 / 3,057 |
| BM25 | 3.263 / 5.092 / 5.393 | 36.7 / 40.4 | 0 | 24 | 0 | 33,954 / 2,322 |
| Dense | 2.795 / 5.381 / 14.275 | 38.4 / 54.4 | 25 | 26 | 0 | 31,605 / 3,075 |
| Hybrid + lexical | 2.839 / 5.020 / 5.041 | 74.8 / 92.2 | 25 | 25 | 25 | 39,104 / 2,319 |

Each latency distribution covers 25 warm in-process trials, including failures and excluding HTTP, indexing and gold trials. The p95 is the nearest-rank 24th value, so the two slow repair failures exceed their arms' p95. BM25's generation count and token totals cover 24 observations. The failed provider call did not return those measurements. The lexical control used the most measured input tokens, and none of the controls reduced warm trial p95 by the 20% required for the latency promotion path. Process peak RSS was 351,174,656 bytes and the shared index was 78,365,306 bytes. Those are run-level figures. Per-arm peak memory, accelerator peak, monetary cost and energy use are unavailable.

## Failure attribution

The custodian's `failure-ledger.json` records each of the 15 protected failed answerable trials and three failures from the two-case validation control. It retains internal case IDs, tags, arm, outcome, the labeled sets, first matching rank at every observed stage, context diagnostics, failure codes, latency and the paired gold status. The protected cases below are described in aggregate.

| Observed category | Evidence and defensible attribution |
|---|---|
| Missing corpus evidence | All 30 protected labeled spans were present in source, parsed and indexed. The three benchmark-unanswerable cases represent expected abstentions. The documented upstream include gaps did not affect this evidence pack. |
| Candidate retrieval and false abstention | BM25's three protected false abstentions lacked the labeled set in its candidates. One Dense false abstention lacked both labeled spans in its candidates. The validation-control BM25 abstention likewise lacked a full set before ranking, with the remaining labeled span below the final cutoff. These are observed losses of labeled evidence. Alternative prompt evidence, if any, still needs examination before attributing the entire outcome to retrieval. |
| Ranking and false abstention | Hybrid and Dense each had one false abstention on the same protected two-span question. Both spans were in the full candidate lists and neither survived the top five. Six lexical false abstentions followed the loss of complete sets between the fused candidates and the final five. Five had a complete set in the rerank input. On the sixth, one span was outside the 20-item pool and the other fell below the final cutoff. Thus all 12 protected false abstentions have an upstream labeled evidence deficit. |
| Context selection and input budget | All 99 trials with packing diagnostics kept every ranked chunk and recorded zero byte-budget omissions. The largest initial prompt was 9,949 bytes. Packing on the BM25 provider-error trial is unobserved. These diagnostics give no positive evidence of a separate selection or input budget bottleneck. They do not measure provider output truncation on failed calls. |
| Generation and citation validation | Two protected trials on the same question, one Hybrid and one Dense, returned `generation_failed/citation_uncovered` after a repair. Final response rejection is attributable to paragraph citation validation. Both trials also lost one required labeled span at ranking. See the case analysis below. |
| Provider failures | One protected BM25 trial on the same question as the Hybrid/Dense ranking-related abstentions raised `ProviderError` in the generation phase. Neither labeled span reached rank five, and packing, call counts and usage were unavailable. The failure classification is provider execution error. The frozen report cannot establish the upstream HTTP, transport or model cause or the response the arm would have produced. The validation `project-configs-asset-paths` Hybrid provider error recurred from M4 in the M6 control, also during generation. That recurrence is separate from the protected BM25 occurrence. |
| Unsupported or incomplete served answers | No protected human verdicts are available. Missing labels from a prompt or citations are diagnostic signals. A complete prompt or a syntactically valid reference does not prove that the answer is correct, complete or supported. |

### Why `citation_uncovered` occurred with labeled prompt evidence

The two protected failures were paired on one multi-hop question. Hybrid and Dense each surfaced both spans as candidates, packed the same labeled span at rank two, and dropped the other span at the final cutoff (candidate rank 18 in Hybrid and 11 in Dense). Each packed all five ranked chunks. Initial prompts were 5,734 and 4,125 bytes, with repair prompts of 5,870 and 4,261 bytes. Both made two generation calls. Neither repair was skipped, and neither trial returned a served answer or citations. The paired gold output returned text with citations and is pending review.

In grounded mode the validator accepts a response-wide citation array when there are no inline references. Once inline references are present, an uncited answer block fails with `citation_uncovered`. This identifies the terminal failure after repair as a citation-placement/coverage error at the generator–validator boundary. Raw rejected completions and the first attempt's precise validation reason are absent from the frozen report. The evidence cannot establish whether the rejected text was substantively valid, whether the missing second span contributed to the citation problem, or whether the output or validator should change. No budget or missing-corpus cause was observed.

The M4 validation case `manifest-run-results` reproduced the same terminal status on Hybrid in the M6 control. One of two labeled spans was packed, the other was absent from the candidate list, and a repair ran within budget. The shared validation symptom justifies investigating the existing generation and citation contract on development/regression cases. These records also warrant keeping ranking and retrieval coverage in the diagnosis. [Grounded validator and repair](../app/generation/generator.py) · [M4 validation results](05-retrieval.md#paired-results)

## Statistical uncertainty and release gates

The ranked hit@5 deltas versus Hybrid were recomputed per paired question, resampling the 21 answerable groups with the existing 2,000-draw bootstrap and seed 0. These intervals address retrieval hits only.

| Comparison versus Hybrid | Hit@5 delta | Grouped 95% interval |
|---|---:|---:|
| BM25 | −18.2 pp | [−33.3, −4.5] pp |
| Dense | −9.1 pp | [−31.8, +13.6] pp |
| Hybrid + lexical | −40.9 pp | [−63.6, −17.4] pp |

The paired supported-answer differences, gold gaps and non-inferiority bounds are unavailable until review is complete. A single answerable trial changes a per-arm rate by about 4.5 points and there are only three protected unanswerable questions. Zero critical events in these three trials cannot establish a tight safety margin. Report small slices with counts and suppress grouped intervals below the existing minimum of eight independent groups.

D03's promotion rule requires a supported-answer gain of at least five points and a positive paired 95% lower bound, or at least 20% lower warm p95 with quality non-inferiority. Both paths apply the adverse-bound five-point regression margins, critical guardrails, module-specific resource checks and no increase in reproducible failures. The existing operational checks and rollback pass, but the missing human verdicts leave quality unverified even for the incumbent. The repeated validation failures and the protected Hybrid failure remain in the record. A reproducible increase over a comparable baseline has not been established. D16 provides no basis for either ship disposition at this checkpoint. [M2 shared gate](03-evaluation.md#shared-promotion-gate) · [D16 acceptance criteria](07-release.md#acceptance-criteria)

## Prioritized remediation backlog

| Priority | Observed failure and evidence | Root cause, component and proposed change | What it replaces, expected benefit and complexity | Required experiment and acceptance criteria |
|---|---|---|---|---|
| MUST | 0/95 protected verdicts across four arms and gold. | Evaluation. Complete the independent blinded claim and answer review and adjudicate scope and support before unblinding. | Replaces the pending review state and raw placeholders with measured metrics. Moderate reviewer effort, no production implementation. | Verify 95 unique typed entries from eligible human review, complete coverage and recorded adjudication. Score per arm, gold and slice, with grouped uncertainty where supported. Apply existing D03 and D16 criteria. |
| MUST | Two protected `citation_uncovered` failures after repair and a recurring validation case. All packed one of two labeled spans. | Generation and citation validation. Reproduce the terminal validation failure with the existing grounded contract in a private development/regression replay. Isolate emitted block attribution, repair behavior and evidence completeness. | Replaces speculation from the terminal status with a reproducible classification. Low to moderate diagnostic effort. | Replay the existing input and a complete-evidence control. Use a sanitized regression fixture if the fault reproduces. Any subsequent fix must restore supported attributed answers in targeted cases, preserve invalid-reference rejection and guardrails, avoid additional reproducible failures, and clear the agreed evaluation gates. |
| MUST | Protected BM25 `ProviderError` and repeated validation Hybrid `ProviderError` during generation. No underlying details in the report. | Provider/generation boundary. Use an isolated development or regression reproduction with private, bounded error capture to identify the failure mode. | Replaces an unclassified transport/model cause with evidence sufficient to decide whether there is a narrow fix. Low to moderate diagnostic effort. | Confirm or document inability to reproduce with pinned runtime and inputs. Preserve provider-error visibility. For any targeted fix, pass its offline fault fixture and show no reproducible increase using paired evaluation. |
| CONDITIONAL | Complete labeled sets were lost before the final cutoff in eight protected false abstentions. Candidate absence explains four others. | Retrieval. If independent review and development reproduction show material end-to-end benefit, test one bounded change to the existing cutoff or pool for the diagnosed ranking failure. Separate candidate absence, where depth helps only if additional evidence is actually retrieved. | Replaces one frozen cutoff or pool setting only if promoted. Expected to recover required evidence for a diagnosed slice. Moderate experiment cost. | Compare fixed arms at one changed setting on grouped development/validation data. Verify complete packed evidence, supported answers, false abstention, runtime, guardrails and execution failures with D03/D16. |
| KEEP | The lexical control lost nine ranked hits versus Hybrid and returned six false abstentions. M4 MiniLM missed the quality gate. M5 verification missed quality and runtime gates. | Retrieval and verification. Retain the incumbent controls and keep both experiments opt-in. | Production replacement is unwarranted. Preserves the validated reference behavior. No implementation effort. | Any later promotion requires the existing D24, D25 or D64 gates, with independent quality and resource measurements. |
| DEFER | All 99 observed packing passes retained every ranked chunk. All protected labeled spans were indexed. | Context and ingestion. Leave the input budget, packer and indexing behavior in place. | No replacement. Avoid changes without an observed loss at those stages. No implementation effort. | Reopen only on a demonstrated selection, budget or ingestion loss with source-to-prompt evidence and a matching experiment trigger. |

### Explicit non-actions

- Keep lexical reranking disabled by default. Keep neural reranking experimental under D25 and semantic verification experimental under D24. Neither was a protected M6 arm. [M4 disposition](05-retrieval.md#disposition-and-handoff) · [M5 disposition](06-context-generation.md#regression-and-disposition)
- Preserve the existing citation validator, model defaults, algorithms, prompts, corpus/index, architecture and production configuration during M6.1. The record does not justify added models, adaptive routing, novel retrieval, more context, additional agents or a broader architecture change.
- Preserve all frozen artifacts and quality thresholds. Do not retry the protected run, use it for tuning and subsequently claim independent final quality, or deploy from this checkpoint.

## Release blockers and proposed next milestone

**HOLD.** The blockers are missing independent answer and gold verdicts, unmeasured supported-answer and critical-slice gates, and unresolved reliability disposition for the observed generator and provider failures. The incumbent remains the comparison and rollback reference. [M6 rollback rehearsal](07-release.md#rollback-rehearsal-and-disposition)

**Proposed M6.2 — Human verdict closure and release reassessment.** Close the blinded review on the existing frozen outputs without new inference. Review the paired arm and gold metrics, then apply D16. Investigate proven failures in development or regression coverage. If remediation changes evaluated behavior, treat the existing protected round as used, freeze a fresh group-separated test split with the custodian before the next release round, and apply the same gates. [Evaluation split policy](03-evaluation.md#mandatory-actions)
