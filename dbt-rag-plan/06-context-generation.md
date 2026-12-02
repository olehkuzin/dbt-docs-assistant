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
