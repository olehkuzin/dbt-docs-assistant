# M4 — Retrieval diagnosis and neural reranking

## Objective

Preserve the four established arms, locate evidence loss and complete a bounded neural reranking experiment (D06–D11, D21). Adopt a new default only through D25 or D64.

## Current repository state

[`Retriever.retrieve`](../app/retrieval/pipeline.py#L72-L118) performs dense search, optional BM25 and equal-weight RRF, then optional lexical scoring on a fused prefix. A BM25-only comparison skips query embedding. Serving settings default to Hybrid, RRF k=60, 20 candidates per branch, 20 rerank candidates and final five. Read serving defaults from `Settings`. A standalone `RetrievalConfig()` has a different rerank default. Historical application behavior preserves encounter order for equal RRF scores, with dense results supplied first. Python's stable lexical sort preserves input order on equal scores. Local dense partial sort and Qdrant ordering have their own tie behavior. Exact order parity must be measured for the chosen snapshot and adapter.

## Relevant existing files and contracts

[Settings](../app/config.py#L49-L57), [BM25 and fusion](../app/retrieval/hybrid.py), [dense stores](../app/retrieval/store.py), [scorer protocol and lexical scorer](../app/providers.py#L351-L390), [service wiring](../app/service.py) and [paired comparison](../eval/compare.py). `Reranker.rerank(query, passages) → list[float]` is the shared boundary.

## Dependencies and prerequisites

Use the M1 contract fixture, M2 grouped validation and promotion rules, M3 audited corpus/index, and M0 pinned local generator and embeddings. Experimental model execution needs a compatible runtime, model and tokenizer revision, license, bounded resource plan and local capability check.

## Mandatory actions

- **D06–D09, D11** Repeat BM25, Dense, Hybrid and Hybrid + lexical with the corrected audited corpus when available. Preserve defaults and compare Dense seriously. Verify underscores, dotted selectors, flags, filters, empty results and tie behavior. Attribute failures to parsed coverage, candidate generation, fusion, rerank input, final ranks, packing or generation before proposing remedies.
- **D21** Add branch order/score, pre/post-fusion order, exact rerank pool, final cutoff, stage latency and fallback reason to existing diagnostic records. Preserve `RetrievalResult` compatibility and bounded diagnostics. Collect full traces in isolated evaluation and bounded/redacted metadata in serving.

## Mandatory experiments

**D10** Start with `Qwen/Qwen3-Reranker-0.6B` as a candidate. Its publisher documents an Apache-2.0 release and local cross-encoder/Transformers examples. On development fixtures verify platform compatibility, actual device placement, model availability, license for the precise artifact and runtime dependencies. Pin model/tokenizer revisions, the query instruction, score extraction, precision/quantization, toolchain and hardware. Reuse an isolated Transformers-based runtime with the published yes/no scoring template as the first candidate path. Probe compatibility in a separate environment. Use a smaller licensed cross-encoder as fallback candidate if the first is infeasible and record why. The app's Ollama adapters call chat and embed endpoints. Neither existing adapter implements the required batched pair-scoring contract. Any alternative runtime must demonstrate that contract explicitly. [Qwen model card](https://huggingface.co/Qwen/Qwen3-Reranker-0.6B) · [Ollama chat](https://docs.ollama.com/api/chat) · [Ollama embeddings](https://docs.ollama.com/api/embed)

- Implement `app/reranker.py` with the existing protocol. Input uses the original query and the same title/heading/text representation as the lexical arm. Output has one finite score per input passage, in input order, higher is better. For Qwen use normalized yes versus no logits per the pinned template. Scores are within-arm rank signals and do not imply calibrated answer confidence. Restore original fused position for equal scores. Never modify evidence text or provenance.
- Use default branch depths 20 + 20, score the first 20 unique fused candidates, and send the same final five and budget to the generator. Pair against unreranked Hybrid and lexical scoring on that exact pool. If enough evidence is outside the prefix, run a separate controlled pool-depth sensitivity test with up to 40 fused candidates and equivalent controls. Any adaptive branch/final depth change uses D38.
- Start at batch size four and a 2,048-token total per-pair input cap, including template. Benchmark batch 1/4/8 on development and freeze before validation. Keep query, title and headings intact. Explicitly record over-limit passage truncation at a safe scoring boundary or fall back on the full request if no safe boundary fits. Only the scorer sees a shortened passage. Record truncated-pair rates and audit their effect on technical code and relevant evidence.
- Enforce no more than one score pass per request, bounded queue/concurrency and memory, a two-second scorer deadline bounded by request time, and explicit runtime close/cancellation. If the runtime cannot stop work in-process safely, use a managed local worker with a hard cleanup boundary for the experiment. Any timeout, unavailable model, misaligned count, malformed/partial batch or nonfinite score discards the entire score attempt and falls back to original Hybrid order. Base embedding/store failures preserve their normal error path. Record fallback and count it as a candidate failure/degraded run in evaluation.
- Measure candidate recall, post-rerank hit/Recall@5, MRR/nDCG, complete evidence packed, supported answer rate, scope and false abstention, cold load, warm p50/p95, CPU/device memory and throughput. Start with an added warm p95 maximum of 1 s and added peak resident/device memory maximum of 2 GiB on the named evaluation device. Record the instrumentation and any unmeasurable resource.

## Components to preserve

D06–D09 preserve the four baseline arms and operators' lexical option. D13, D18 and D19 preserve provider integrations, snapshot/filter semantics and access controls.

## Conditional actions and activation criteria

- **D25** Promote only if the M2 shared gate passes against Hybrid, packed complete evidence improves over or matches lexical with non-inferior final quality, and the M4 timing, memory and reliability gates pass. Budget compliance alone cannot justify promotion. Reject or postpone if quality is inconclusive, freshness/scope regresses, scores are unreliable, or runtime is incompatible.
- **D64** Evaluate a switch to an existing arm only if renewed paired results meet the M2 shared gate and M6 verifies the frozen release. The eight-case runs support keeping all four controls.
- **D23, D27, D31–D41, D60–D61** Use the [optional activation criteria](08-optional.md#conditional-actions-and-activation-criteria) for extraction and retrieval variations. Change one variable at a time.

## Explicit non-actions

Keep equal RRF, existing embeddings, store and defaults until evidence meets the promotion gates. Exclude new retrieval databases, late interaction, learned sparse, training and hosted scorers outside approved scope (D07–D09, D42–D46, D55).

## Current-to-target replacement mapping

| Current | Target | ID |
|---|---|---|
| `Reranker` and `LexicalReranker` in providers | Same, with an opt-in `app/reranker.py` implementation | D09–D10 |
| Counts and candidate union in retrieval result | Add diagnostic branch ranks, pool, fallback and stage durations | D11, D21 |
| Hybrid default and lexical option | Same, with a promotion decision separate from trial | D08–D09, D25, D64 |

## Proposed implementation sequence

1. Save pinned ranking fixtures and four-arm paired run.
2. Add diagnostics and test that they leave order and scoring unchanged.
3. Validate local candidate runtime, build the adapter and inject it only in the comparison arm. Freeze batch, input cap and resource budget on development.
4. Evaluate on validation with paired outcomes, representative misses and latency. Decide promote candidate for M6, retain experimental only, reject or block.
5. Freeze retrieval settings passed to M5. Recheck the combined pipeline in M6 if a candidate advances.

## Tests and evaluation methodology

Use [retrieval](../tests/test_retrieval.py) and [comparison](../tests/test_comparison.py) fixtures. Test BM25 skipping embeddings, protected scope filters, empty/equal scores, scorer input order and batch invariance, malformed/missing/extra scores, unavailability, deadline and full Hybrid fallback. Offline deterministic tests use injected scores without model downloads. Follow the [M2 shared promotion gate](03-evaluation.md#shared-promotion-gate) and review source-vs-table freshness explicitly.

## Acceptance criteria

All four incumbent/control arms remain executable. D11 can explain each sampled miss with the correct stage. D10 delivers an isolated tested adapter and a paired scored run with explicit adoption disposition. If local inference is blocked, report the attempted runtime and reason and keep the live experiment gate open. No default changes with an open or failed gate (D25, D64).

## Compatibility and security requirements

Preserve public API, filters, snapshot identity, CLI and settings. No model-specific code in retrieval beyond the scorer contract. No automatic download or runtime import in default serving or offline CI. Keep trace content redacted and local experimentation inside elapsed-time and resource limits (D13, D18–D20).

## Rollback strategy

Disable the neural experiment or restore frozen Hybrid config. Keep the lexical arm and existing archive readable. Revert diagnostic and adapter changes independently if necessary (D10, D21, D25).

## Required completion report

Record corpus, config and model identities, commands, batch/device measurements, ranked and packed evidence deltas, all four arm results, fallbacks and errors, paired quality and resource gates, decision/disposition, blockers and exact rollback config.
