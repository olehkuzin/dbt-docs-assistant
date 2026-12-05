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

## Experiment freeze

The trial uses the M3 audited Ollama archive at generation `61a4ad6781a84678915aac45e96a883f` and SHA-256 `0b7e615ac5ccfd5a3a5d8329d5a26f6a8662053f456ebcd5e153e35a41a91fd4`. Its pinned corpus, Ollama model digests, grounded prompt, final five, and context budget apply to every arm. Hybrid is the incumbent. Lexical and neural rerankers receive the same first 20 unique fused passages from dense and BM25 branches of size 20 each. The 25 independently approved validation questions are the paired quality set. The eight historical questions check the predicate and source freshness. M6 owns the final split.

The primary measure is fully correct, complete and supported answers reviewed against the rubric and cited text. Review freshness, adapter/version scope and private-data abstention explicitly. Apply the M2 grouped 95% interval and material-regression rules, plus zero scorer failures, a warm scorer p95 at most one second, and at most 2 GiB additional measured resident/device memory. A pool-depth sensitivity run is triggered when at least two validation questions have a complete indexed evidence set somewhere in the first 40 fused passages but none in the first 20. This comparison keeps retrieval settings fixed.

The development probe used `commands-build`, `dbt-jinja-functions-local-md5` and `resource-properties-unit-test-overrides`. Qwen was viable on the short correctness probe but its request-scale trials failed on the Apple M3 Max. The fallback validated for the paired run is `cross-encoder/ms-marco-MiniLM-L6-v2` revision `233902d25c440f23af6f7d6e94d2946bac0bee0a` in CPU FP32 with four Torch threads. Its effective cap is 512 tokens, including the pair template, because the checkpoint's positional limit is lower than M4's 2,048-token ceiling. Development froze batch size one as the fastest of batches 1, 4 and 8 with the same successful top-five orders. The two-second deadline and original Hybrid fallback apply throughout validation.

### Development runtime and reproduction

The isolated worker ran on an Apple M3 Max with Python 3.12.13, Torch 2.9.1, Transformers 4.57.6, Tokenizers 0.22.2 and Safetensors 0.8.0. It loaded local safetensors and recorded the model, tokenizer and config file digests. The experiment pins Ollama `qwen3.6:latest` and `qwen3-embedding:0.6b` through the M3 archive's model metadata. The two cross-encoder checkpoints are Apache-2.0. [Qwen checkpoint](https://huggingface.co/Qwen/Qwen3-Reranker-0.6B/tree/e61197ed45024b0ed8a2d74b80b4d909f1255473) · [MiniLM checkpoint](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2/tree/233902d25c440f23af6f7d6e94d2946bac0bee0a)

Qwen's BF16 MPS worker assigned about `0.997` to the relevant smoke passage and `0.000015` to the unrelated passage using normalized yes/no scores. Batch sizes 4 and 8 failed all three representative warm pools on MPS allocation. Batch size 1 hit the two-second deadline on the first pool and the supervisor killed the worker. The worker allows one in-flight request, with a bounded message and model-specific token limit. A failed scorer attempt discards its scores and restores the whole fused Hybrid order. Score truncation preserves query, title, headings and whole fenced code blocks in the retained prefix. The generator receives original chunks.

| MiniLM batch | `commands-build` | `dbt-jinja-functions-local-md5` | `resource-properties-unit-test-overrides` | Fallbacks |
|---|---:|---:|---:|---:|
| 1 | 262 ms | 228 ms | 248 ms | 0 / 3 |
| 4 | 299 ms | 312 ms | 315 ms | 0 / 3 |
| 8 | 292 ms | 354 ms | 324 ms | 0 / 3 |

The probe safely shortened four of 60 pairs. It allowed boundaries after whole lines outside fences and after prose sentences. All three MiniLM batches produced the same final top-five order on each probe pool. The standard hash/fake comparison kept exact candidate and final order, scores, packed IDs, answers and citations across all 32 control trials before and after the diagnostic change.

```bash
m4_dir=data/comparison/m4-retrieval
uv venv --python 3.12 "$m4_dir/runtime"
uv export --frozen --no-dev --no-emit-project --format requirements-txt \
  --output-file "$m4_dir/app-requirements.txt"
uv pip install --python "$m4_dir/runtime/bin/python" \
  -r "$m4_dir/app-requirements.txt" torch==2.9.1 transformers==4.57.6 hf-xet==1.2.0
```

Download the two pinned snapshots with `huggingface_hub.snapshot_download` in the isolated runtime, including `model.safetensors`, tokenizer files and `config.json`. Set `m4_model` to the snapshot directory for the chosen scorer. Set `m4_archive` to the audited SHA-256 above and copy the M3 index and `comparison-embedding.json` into `$m4_dir/live/ollama`. Copy the matching M3 corpus into `$m4_dir/corpus`.

```bash
export RAG_ENABLE_RERANK=false RAG_VECTOR_STORE=local PYTHONHASHSEED=0
for m4_batch in 4 1 8; do
  .venv/bin/python -m eval.compare --corpus "$m4_dir/corpus" --workdir "$m4_dir/live" \
    --dataset eval/benchmark_dev.jsonl --require-reviewed --reuse-archive-sha256 "$m4_archive" \
    --neural-python "$m4_dir/runtime/bin/python" --neural-model "$m4_model" \
    --neural-batch-size "$m4_batch" --probe-neural commands-build dbt-jinja-functions-local-md5 \
    resource-properties-unit-test-overrides --out "$m4_dir/probe-$m4_batch.json"
done
.venv/bin/python -m eval.compare --corpus "$m4_dir/corpus" --workdir "$m4_dir/live" \
  --dataset eval/benchmark_validation.jsonl --require-reviewed --reuse-archive-sha256 "$m4_archive" \
  --neural-python "$m4_dir/runtime/bin/python" --neural-model "$m4_model" --neural-batch-size 1 \
  --out "$m4_dir/live/benchmark_validation.json"
```

The historical comparison uses `eval/heldout.jsonl` and the same settings, with the versioned-label approval flag omitted for that legacy input. Development and validation reports, worker metrics and review artifacts are local scratch files under `data/comparison/m4-retrieval/`. The isolated smoke evaluation passed hit@5 of 1.0 in all six configurations. `make lint`, `make typecheck`, `.venv/bin/ruff format --check .` and `PYTEST_ADDOPTS= .venv/bin/pytest -o addopts= -q` passed, with 295 backend tests. Focused cases cover technical identifiers and scope filters, score alignment/ties, fallback on invalid batches and deadlines, child cleanup, and preserving evidence across the four incumbent arms.

## Completion report

D06–D09 and D11 passed the exact offline parity fixture and the live five-arm comparison. D21 records the ordered and scored dense and BM25 branches, fused candidates, score pool, and final ranks. It also records checkpoint timings, embedding and reranker attempts, and scorer fallback. A miss in one branch is diagnostic only when the other branch retains the passage. Default traces keep bounded timing and call metadata. Full orders are captured in isolated comparison. Packing and generation call counts that cannot be observed separately from the outer generation call are left unavailable.

### Paired results

The approved validation set has 19 answerable and 6 unanswerable cases. The review used the blinded packet workflow to judge 89 generated answers, including gold-context answers, against the rubric and cited text. Claim annotations cover the required claims and material exceptions. The table counts errors in the supported-answer denominator. Packed completeness uses samples with a recorded packing result. All 19 answerable cases had complete evidence in the index.

| Arm | Hit / 19 at 5 | Recall@5 | MRR@5 | Complete at 5 / 19 | Complete packed | Fully supported / 19 | Appropriate abstentions / 6 | False abstentions / 19 | Errors |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Hybrid | 16 | 0.789 | 0.512 | 14 | 14 / 18 | 14 | 6 | 3 | 2 |
| BM25 | 14 | 0.684 | 0.589 | 12 | 12 / 19 | 15 | 6 | 4 | 0 |
| Dense | 10 | 0.447 | 0.408 | 7 | 7 / 19 | 12 | 6 | 5 | 0 |
| Hybrid + lexical | 12 | 0.579 | 0.359 | 10 | 10 / 19 | 13 | 6 | 5 | 0 |
| Hybrid + MiniLM | 16 | 0.763 | 0.737 | 13 | 13 / 19 | 12 | 6 | 4 | 0 |

The five arms share the audited generation and pinned Ollama versions. Lexical and MiniLM used the same fused prefixes. Each scored 20 passages per query. At the 20 cutoff, the fused pool contained a complete set for 15 of 19 answerable questions. The full union added zero complete sets, so the 40-passage sensitivity trigger did not fire. Graded relevance was unavailable, so nDCG@5 is unavailable.

For MiniLM, the exact labeled set for `manifest-run-results` was already incomplete in both branches. `var` and the run hooks had full evidence in the scoring pool and lost it by the top-five cutoff. The response on `severity-warn-precedence` had evidence in the prompt and overgeneralized warning promotion. The `dispatch` and model-version responses added unsupported scope claims. The first run's Hybrid provider error on `asset-paths` and citation-validation error on `manifest-run-results` both reproduced in the two-case repeat. The original trials remain in the paired denominators. The historical comparison produced six supported answers each for Hybrid, Dense and MiniLM, five for BM25 and three for Hybrid with lexical reranking. All five arms cited the predicate rule and abstained on both private questions. MiniLM gave the whole-source freshness selector. BM25 gave a single-table selector despite packing the labeled whole-source passage. The lexical arm missed freshness before generation.

MiniLM attempted 25 complete scoring passes and scored all 500 pairs at approximately 71 pairs per second. It had zero fallbacks. Added scorer p50/p95 were 256/444 ms, cold worker startup was 1.47 seconds, and peak worker RSS was 412 MiB. The CPU worker used no device allocation. Tokenizer replay reproduced all 37 shortened inputs. Nineteen shortened passages omitted fenced blocks from the scoring suffix. The labeled span in the one shortened pair that contained labeled evidence survived. The model received original chunks for generation. The parent process and Ollama have separate resource scopes.

### Disposition and handoff

The MiniLM supported-answer change versus Hybrid was **−10.5 percentage points** over 19 cases in 14 groups. The grouped 95% interval was **[−35.7, +8.7] percentage points**. MiniLM passed the scorer resource limits and missed the answer-quality gate. BM25 improved the point estimate by 5.3 points, with an interval of [0.0, +18.8], alongside a whole-source freshness error. Keep Hybrid under D25 and D64. The frozen M5 retrieval configuration uses the original audited Ollama generation, equal-weight RRF at `k=60`, 20 candidates per branch, five final chunks and lexical reranking disabled. The experimental scorer runs only through the opt-in comparison entry point.

Local artifacts under `data/comparison/m4-retrieval/live/` include `benchmark_validation-reviewed.json`, `heldout-reviewed.json`, their Markdown reports, `validation-error-repeat.json` and `truncation-audit.json`. The reviewed reports derive corrected loss positions from the recorded stages. The raw comparison JSON preserves the measured execution. The protected final split stays reserved for M6.

**M4 complete.** M5 can use the frozen Hybrid configuration and the audited archive.
