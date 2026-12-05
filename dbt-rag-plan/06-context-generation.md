# M5 — Evidence selection and semantic verification

## Objective

Make evidence selection independently testable and evaluate whether claim verification improves grounded answers while preserving the existing citation and answer outcomes (D12, D14–D15, D21).

## Current repository state

`Generator.generate` greedily packs ordered retrieval results by full rendered UTF-8 bytes under the token-named setting. It tests system, question, history, headers and passages, skips oversized chunks whole and assembles contiguous turn-local references from selected chunks. The prompt step returns an alias lookup. The result carries packed IDs, while the API exposes retrieved chunks and citations. Ollama configures a combined context allowance and separate output cap. Grounded repair appends instructions after the first packing check, and strict recovery has a different system prompt. Measured template and repair-path adequacy remains open.

Generation has typed JSON, literal-first parsing, grounded paraphrase/translation, strict extractive guarantees and explicit outcomes. Grounded retry re-asks with the same evidence and requested language on validation failure. Strict recovery can select at most two known aliases and project stored source text. Honest initial abstentions bypass repair. Grounded attribution and strict matching establish traceability. Claim support, contradiction, completeness and question scope are currently unverified by runtime semantics.

## Relevant existing files and contracts

[Context and prompt](../app/generation/generator.py#L99-L141), [JSON parsing and citation validation](../app/generation/generator.py#L143-L303), [generation and repair](../app/generation/generator.py#L366-L452), [Ollama configuration](../app/providers.py#L511-L553), [API outcome fields](../app/api/schemas.py#L40-L79) and [web types](../web/src/types.ts). The [target ownership](02a-target-structure.md#module-ownership-and-contracts) defines the context and verifier contracts.

## Dependencies and prerequisites

Use M1 parity fixtures, M2 reviewed semantic labels and gate, M3 audited provenance and M4 frozen retrieval arms. Keep generator, prompt, source revision and context settings fixed during semantic trials unless the planned variable requires a change.

## Mandatory actions

- **D12** Extract one `app/context.py` module owning source formatting, greedy selection and alias lookup. Define `pack_context` taking ordered candidates, a byte budget and a renderer accepting selected evidence. Return packed chunks/IDs, exact system/user text, alias map and omission reasons. Keep prompt framing in generation. Re-export `build_context` from its old import while active tests/callers use it. Match existing result, provider call counts and prompt bytes before changing budget behavior.
- **D12** Test hard input bounds and invalid evidence, full serialized prompts, multilingual text, long history and every repair/selection prompt. Keep intact code, source offsets/version and a stable alias-to-packed-excerpt mapping. Measure packed vs dropped/duplicate evidence. Use the existing byte policy first. Account separately for the output allowance and measured provider template overhead. If a repair prompt exceeds a safe bound, keep the validation failure visible and omit the extra call. Submit any correction after the parity change. A missing selection remains `no_context`. An invalid input or failed execution has a distinct diagnostic and preserves the existing API/error contract.
- **D21** Add visibility into packed vs retrieved evidence, bytes and token usage where known, pack/generate/repair/verify durations and call counts. Keep default operational trace content redacted and protect experimental review artifacts.

## Mandatory experiments

**D15** Implement `app/generation/verification.py` independently of the serving policy. Its input is the original question and requested scope, validated answer, exact packed evidence and citation lookup. Output includes atomic claim text, supporting/counterevidence aliases and offsets, verdict, scope findings, uncertainty, completeness and cost. It never uses prior assistant answers as factual evidence.

1. Extract atomic, material claims from prose, tables and code. Preserve identifiers, negation, numeric bounds, version, adapter, environment, config precedence and source/table scope. Separate required facts from optional assertions and test extraction against independent annotation. Review conservatively when translation or ambiguous scope obscures the claim.
2. Map each claim to the exact cited spans, allowing multiple jointly supporting spans. Record missing citations and evaluate relevance as well as entailment. A claim can be supported, contradicted, insufficient, or uncertain. Use packed evidence only. A complete answer covers every required fact in the rubric during eval. Runtime estimates scope and answerability without accessing gold labels.
3. Compare current citation validation alone, a deterministic scope/identifier/negation checker, and a single bounded local LLM-based verification pass using the existing client contract. Use typed schema and exact evidence references and independently blinded human verdicts. The same pinned model is an eligible scorer if it is independently evaluated. An NLI model may be tried inside D15 when development evidence shows inadequate latency or classification from the first candidates. Check NLI's code, joint evidence and translation limitations. Avoid using generator self-ratings as ground truth.
4. First run shadow mode with no answer alterations. Test a bounded policy in evaluation. Retain supported text, remove independently unsupported optional statements or provide explicitly incomplete supported text, and abstain if required facts cannot be answered safely. Revalidate citations and the revised whole answer before counting it as served, with no second model call in the initial candidate. A supported partial answer keeps `answered` and is still incomplete according to review. Preserve strict verbatim behavior by retaining whole validated excerpts only and rebuilding citations from retained blocks.
5. Limit the first candidate to 12 claims, up to three cited spans per claim within a frozen context/output budget, one verification call, and three seconds or remaining request time, whichever is smaller. Record over-limit cases as unverified/uncertain and avoid implying complete coverage. Treat malformed output, timeout and missing runtime as verifier errors. Shadow returns the incumbent response plus diagnostics. Trial policy failure uses a marked degraded fallback to the citation-validated incumbent, counts the verifier error separately and earns no abstention credit from the verifier. Claims removed by policy are included in evaluation accounting.

## Components to preserve

D13–D14 preserve existing providers, prompts as controls, literal JSON precedence, existing citation forms, response shape and grounded/strict/basic behavior. D19 preserves the fact that sources and history are untrusted and private information is outside scope.

## Conditional actions and activation criteria

- **D24** Promote enforcement only after the [M2 shared gate](03-evaluation.md#shared-promotion-gate) and verifier-specific gates pass. Require at least 90% precision on flags for materially unsupported/contradicted claims and at least 70% recall in reviewed validation and zero new critical guardrail failures. Report sample sizes and paired intervals. Require improvement in claim-support or scope errors alongside full-answer quality non-inferiority. Reject a policy that reduces unsupported claims by omitting required facts or increasing false abstention beyond the M2 margin. Initial added warm p95 budget is 2 s and memory budget 3 GiB on the named device. Inadequate examples, inconclusive measured benefit or unacceptable cost leaves verification in shadow/experimental use.
- **D26** Try pinned tokenizer-aware accounting when byte packing demonstrably wastes useful context or fails provider/template safety. Match template/version and output reservation, measure provider prompt counts and overhead, and preserve the byte control where tokenizer metadata is unavailable.
- **D27, D30, D37–D39** Parent expansion, deduplication, corrective retrieval, dynamic Top-K and MMR require documented loss patterns and the [optional experiments](08-optional.md). Keep them separate from D12 parity and D15 comparisons.

## Explicit non-actions

No replacement of citation validation with semantic scoring, forced new provider or generator model, fixed global token conversion, new public answer status, request recursion, or autonomous command execution (D13–D14, D19, D24, D50).

## Current-to-target replacement mapping

| Current | Target | ID |
|---|---|---|
| Generator's inline packing and source labeling | Pure `app/context.py` with prompt-renderer input. Generator retains framing | D12 |
| Generator's schema, citation validation and recovery | Preserve current semantics and outcome fields | D14 |
| Manual semantic quality review | Independent verifier trial and claim-level evaluation with current control | D15 |
| Single generation latency field | Add bounded pack/generate/repair/verify diagnostics | D21 |

## Proposed implementation sequence

1. Pin baseline outputs and prompts using fake responses. Extract context and demonstrate exact parity.
2. Add budget diagnostics and guard fixes as separate changes. Re-run scope and generation controls.
3. Build annotated claim cases and deterministic checks, then trial the bounded model verifier in shadow mode.
4. Compare shadow verdicts, enforcement outcomes and costs with the incumbent and record adoption or rejection. Freeze the candidate policy and fallback before M6.

## Tests and evaluation methodology

Extend [generation](../tests/test_generation.py), [grounded](../tests/test_grounded_generation.py), [repair](../tests/test_generation_repair.py), [hardening](../tests/test_hardening.py) and [API](../tests/test_api.py) tests. Include empty/oversize context, UTF-8 boundary, long history and repair, skipped alias order, fences, malicious docs/history instructions, invented aliases and malformed/incomplete replies. Add predicate, freshness source vs table, `clean-targets` example vs defaults, `full_refresh` precedence, translated answers, jointly supported claims, contradictions, wrong adapter/version, private duration/budget and provider/verifier timeout. Track all M2 answer metrics together, including verdict precision/recall, false abstention, valid answers lost and extra compute.

## Acceptance criteria

Context extraction meets byte-for-byte, alias, selected-ID and public-outcome parity. Unsafe context is bounded and observable. Trial verifies claim and scope contract with fixtures, paired outcomes, reviewer measurements, known limitations and disposition. Unavailable measured inference keeps the live experiment gate open. Production enforcement remains gated by D24 and M6.

## Compatibility and security requirements

Keep current API outcomes `answered`, `insufficient_context`, `generation_failed`, `no_context` and existing HTTP errors. Treat scope/evidence text as untrusted. Protect exact input and output in evaluation artifacts. Keep model failures and abstentions separate and preserve attribution and docs-only scope (D14, D19–D20).

## Rollback strategy

Revert context parity extraction independently of changes in budgets or verification. Turn off verifier and restore the fixed budget/packing configuration while retaining the existing citation and recovery checks (D12, D14–D15, D24, D26).

## Required completion report

Record parity fixtures and commands, baseline/candidate config, packed evidence and omission diagnostics, claim and scope errors, reviewer agreement, paired quality and cost metrics, fallbacks, disposition, unverified gates and rollback.

## Completion report

### Packing, parity and budgets

`app/context.py` owns source formatting, greedy packing, contiguous aliases and omission reasons. `app/generation/generator.py` owns prompt framing and re-exports `build_context`. The extraction commit `4d010db` matched the pre-change baseline byte for byte on 15 fake-provider cases across all three prompt variants. The fixture matrix covered original responses, repairs, abstentions, empty context, oversized candidates, SQL and multilingual history. It compared each system and user message, alias mapping through citations, packed IDs, provider output limits, call count and result. The subsequent guard preserved that matrix and added a boundary fixture where the initial rendered UTF-8 prompt fits and the grounded repair does not. That fixture retains `generation_failed` with one model call. Strict repair preserves its separate prompt and 1,024-token output cap. Neither pack nor repair truncates source chunks.

D21 reports packing, generation and repair timing, retrieved and packed counts, duplicate IDs, input bytes, output caps and provider tokens when returned. The guard checks each actual system and user message, including repair instructions and retained history. Tokens reported by Ollama include provider framing. The byte limit and the model's output reservation remain separately observable. Provider template overhead is not attributed to an exact tokenizer count. Operational traces store bounded diagnostics. Full verification artifacts stay local.

### Semantic trial

The trial replays the original question, citation-validated response and exact packed evidence from the reviewed M4 controls. It checks the archive SHA-256 `0b7e615ac5ccfd5a3a5d8329d5a26f6a8662053f456ebcd5e153e35a41a91fd4` and generation `61a4ad6781a84678915aac45e96a883f`. Generator, prompt, source revision and retrieval inputs therefore match M4. Labels do not enter the verifier. Claim boundaries preserve offsets, code/table blocks and strict excerpts. Compound claims within one sentence can remain grouped. The local model pass checks exact evidence aliases and quotes, with a cap of 12 claims and three spans per claim, a 9,000-byte input limit, a 720-token output cap and a three-second deadline. It runs in shadow and the same output drives the experimental retain, trim, partial or abstain policy. The revised whole answer goes through existing citation validation. A verifier failure records degraded fallback and preserves the incumbent response.

The initial `qwen3.6:latest` verifier timed out on all 17 historical answers. On the validation pair, 27 attempts timed out and two answers exceeded the input bounds. A smaller local trial used `qwen3:1.7b` Q4_K_M at digest `8f68893c685c3ddff2aa3fffce2aa60a30bb2da65ca488b61fff134a4d1730e7`. The measured configuration kept the same caps and policy. Ollama reported about 2.02 GiB resident on device in one sample on Apple M3 Max. That sample does not establish a peak. The synthetic warm-up loaded the runner and did not return a completed response within its output cap. [Ollama model artifact](https://ollama.com/library/qwen3:1.7b)

| Smaller verifier | Answered incumbent trials | Valid verdict batches | Invalid or incomplete output | Deadline errors | Input limits | Scorer p50 / p95 |
|---|---:|---:|---:|---:|---:|---:|
| Historical, Hybrid/BM25/lexical | 17 | 7 | 9 | 1 | 0 | 1.89 / 3.01 s |
| Validation, Hybrid/MiniLM | 29 | 9 | 11 | 7 | 2 | 2.08 / 3.01 s |

Using the existing source-reviewed outcomes, the deterministic check flagged the BM25 whole-source freshness error and missed the other two historical answer errors. The model verifier flagged no known historical error and flagged two supported predicate answers. It incorrectly marked the statement about accepting valid SQL without syntax validation as contradicted. The policy retained each predicate answer's core claim and discarded that supported detail. On validation, neither checker flagged the three known answer errors in the replayed arms. The experimental policy made zero validation revisions and introduced zero new abstentions. Aggregate validation answer quality therefore matches the incumbent replies. These are exploratory answer-level checks against prior source reviews. Independent blinded human claim verdicts and population-level claim precision and recall remain unmeasured.

```bash
m5_dir=data/comparison/m5-context
m4_dir=data/comparison/m4-retrieval/live
m5_digest=8f68893c685c3ddff2aa3fffce2aa60a30bb2da65ca488b61fff134a4d1730e7
.venv/bin/python -m eval.verify --index "$m5_dir/ollama" \
  --report "$m4_dir/benchmark_validation-reviewed.json" --arm hybrid --arm hybrid_neural \
  --verifier-model qwen3:1.7b --verifier-digest "$m5_digest" --warmup \
  --out "$m5_dir/validation-small-verifier.json"
```

The scratch index is a copy of the M4 Ollama archive. The historical verifier uses `heldout-reviewed.json` with `--arm hybrid --arm bm25 --arm hybrid_rerank`. The same-model control omits the alternate verifier flags. Raw artifacts and the reviewed flag comparison are under `data/comparison/m5-context/`. The protected final split stays reserved for M6.

The 44-unit historical claim audit found five material errors in the prior source reviews. The model caught zero and both of its flags were false positives. Claim precision and recall on this exploratory sample were 0/2 and 0/5. A shuffled claim review packet with exact citation excerpts and a separate key is available in the scratch directory. That packet has no human labels yet.

### Regression and disposition

The post-guard `eval.compare` repeat used the SHA-pinned scratch archive with `RAG_ENABLE_RERANK=false RAG_VECTOR_STORE=local PYTHONHASHSEED=0`, `--dataset eval/heldout.jsonl` and `--reuse-archive-sha256`. All four live arms cited the predicate rule and abstained on both private questions. Reviewed outcomes matched M4's counts. Hybrid and Dense each supported six answers, BM25 supported five, and lexical reranking supported three. All six gold answers were supported. No live arm execution failed. The 32 arm trials used 32 generation calls. The largest initial serialized prompt was 8,040 bytes and the largest reported prompt token count was 1,934. Deterministic before-and-after comparison also retained all 32 answers, citations and stage IDs. The 308 backend tests, Ruff, mypy, format checks and offline smoke evaluation passed. Graphify was refreshed and resolved the generator's new `pack_context` call.

**M5 complete.** Reject experimental enforcement under D24 based on invalid verdict batches, latency and false positives. D26 remains conditional. For M6, freeze the audited M3 archive, the M4 Hybrid retrieval configuration, the bounded M5 byte packer and citation-validated generation. The original prompt/retrieval controls and parity-only extraction commit support rollback. The verifier is an evaluation command excluded from the serving path.
