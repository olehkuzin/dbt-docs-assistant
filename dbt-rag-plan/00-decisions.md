# Decision register

| ID | Status | Current / reported | Target | Reason / gate |
|---|---|---|---|---|
| D01 | MUST audit | Existing modular `app/` package | Verify contracts and refactor only where the next change needs it | Preserve CLI/API and outputs |
| D02 | MUST | Mutable model tag `latest` | Record immutable model digest/revision, quantization and runtime | Reproducibility; do not silently upgrade |
| D03 | MUST | 8 questions | Regression suite + labeled development/validation/held-out benchmark | Diagnose errors and prevent leakage |
| D04 | MUST | Ingestion omitted a critical snippet; fix merged | Validate source-to-index coverage, parse structure, resolve includes as needed | Prevent missing evidence |
| D05 | CONDITIONAL | Existing chunking (inspect) | Contextual enrichment, parent-child expansion | Adopt independently only if validation improves |
| D06 | KEEP | BM25 | Existing BM25 baseline | Exact technical identifiers |
| D07 | KEEP | Qwen3-Embedding-0.6B | Existing dense baseline | Strong observed quality; no automatic upgrade |
| D08 | KEEP | Hybrid + RRF, up to 20 per retriever | Same default baseline | Robust exact/semantic combination |
| D09 | MUST | Lexical reranking variant | Experimental baseline only, not production default | 3/6 supported vs hybrid 5/6 in old run |
| D10 | CONDITIONAL | Lexical reranker is an evaluation arm | Try a local cross-encoder if validation repeatedly loses valid evidence between candidate retrieval and the prompt | Compare with incumbent on the same candidate pool |
| D11 | CONDITIONAL | 20 candidates each | Tune 20/40 and rerank depth | Recall/latency trade-off |
| D12 | MUST measure | Up to five passages within a UTF-8 byte budget | Measure dropped and duplicate evidence, then test model-aware token accounting with the current packer as control | Preserve code and support; adaptive K conditional |
| D13 | KEEP | Ollama qwen3.6:latest | Same resolved generator baseline | Isolate retrieval improvements |
| D14 | MUST | Grounded generator | Typed answers, verified citation IDs and evidence spans, explicit abstention | Prevent unsupported facts |
| D15 | MUST assess | Manual claim review in eval | Add scope and claim-support fixtures. Trial a runtime verifier for recurring errors | Measure correctness, false abstention, and cost |
| D16 | CONDITIONAL | Single retrieval pass | Bounded corrective retrieval / query rewriting | Only when recoverable retrieval failures justify cost |
| D17 | CONDITIONAL | Equal RRF weights | Weighted RRF or query routing | Only if stable category-specific gains |
| D18 | CONDITIONAL | Existing storage | Qdrant/other DB only for demonstrated scale/filter/concurrency need | Avoid infrastructure migration by default |
| D19 | DEFER | Docs-only | Private artifacts, lineage, tool execution | Separate product scope and authorization |
| D20 | DEFER | No fine-tuning reported | Fine-tuning, ColBERT/SPLADE, multi-agent orchestration | Complexity before proven need |
| D21 | MUST | End-to-end timing | Stage traces, errors, model calls, tokens | Identify bottlenecks |
| D22 | KEEP | Existing UI/runtime | Preserve interface; no frontend rewrite | Not a quality bottleneck shown by report |

Unknown current implementation details must be verified before editing. Model names are candidates, not verified compatibility with the user's runtime/hardware. Do not claim SOTA without comparable independent results.
