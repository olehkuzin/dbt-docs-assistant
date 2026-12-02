# M4 — Retrieval (MUST + CONDITIONAL)

Keep BM25, dense Qwen3-Embedding-0.6B, hybrid RRF and lexical reranker as experimental controls. Hybrid remains incumbent, lexical reranker not default. Verify identifier tokenization for underscores, flags and dotted selectors; fix demonstrated breakage with tests. Do not replace RRF or embedding model merely for novelty.

Consider a neural reranker only when the validation set shows recurring failures where an acceptable evidence set enters the candidate pool and fails to reach the prompt. Confirm that these are ranking losses and check whether fusion, the rerank input cutoff, or packing caused them. If justified, use the existing reranker boundary to test a small local cross-encoder. Verify runtime, license, hardware, score semantics and truncation. Document a runtime blocker if the experiment cannot run. Keep query/document pairing and provenance; batch within resource limits; deterministic sorting and timeout fallback to incumbent. Compare same candidate pool, same context budget and generator. Measure candidate recall, post-rerank recall/nDCG, answer quality and latency. Test depth 20 vs 40 separately after controlled baseline; no forced upgrade.

Conditional: larger embeddings, weighted RRF, exact identifier boosts, metadata filtering where version/scope ambiguity documented, late interaction only after residual errors justify it. Reindex per embedding model, do not mix vectors.

Gate: record whether the trigger fired. If it did, report adapter tests and the paired comparison. Enable a reranker only if the M2 promotion rule passes. If worse or inconclusive retain hybrid. Report error examples, including source freshness. Rollback config flag.
