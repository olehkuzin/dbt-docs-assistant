# Held-out comparison

This report records the historical deterministic control. See the [baseline runbook](development.md#rerun-the-corrected-corpus-baseline) for a live comparison on pinned docs.

Chat `fake/extractive-stub`. Embeddings `hash/hash`. Prompt `grounded`. Serving arm `hybrid`.

Upstream revision `unrecorded`. Corpus SHA-256 `18f64daee34aafc68d434d3a6d3df106ff631f5c896883278c30bfcb9eca98ae`. Dataset SHA-256 `68d3526b161582cdf9aed318bbfc895faab41666f2fae76a6e5963f12592b2ff`.

| Arm | Supported | Incorrect | Unsupported | Appropriate abstention | Missed answer | Error | Needs review | p50 ms | p95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| hybrid | 3 | 5 | 0 | 0 | 0 | 0 | 0 | 10.5 | 12.6 |
| bm25 | 1 | 7 | 0 | 0 | 0 | 0 | 0 | 9.0 | 11.3 |
| dense | 2 | 6 | 0 | 0 | 0 | 0 | 0 | 0.6 | 0.7 |
| hybrid_rerank | 0 | 8 | 0 | 0 | 0 | 0 | 0 | 11.3 | 13.8 |

Latency includes retrieval, packing, generation and validation in-process. It excludes indexing, HTTP and oracle runs.

## Per-question evidence

Each row tracks one labeled span. A dash means the stage was unavailable. Correctness and factual support require review of the served answer and cited text.

| Question | Arm | Parsed | Indexed | Candidate | Ranked | Packed | Cited | Outcome | Gold context |
|---|---|---|---|---|---|---|---|---|---|
| backfill | hybrid | yes | yes | yes | yes | yes | yes | Incorrect | Supported |
| backfill | bm25 | yes | yes | yes | yes | yes | yes | Incorrect | Supported |
| backfill | dense | yes | yes | yes | yes | yes | yes | Incorrect | Supported |
| backfill | hybrid_rerank | yes | yes | yes | yes | yes | yes | Incorrect | Supported |
| override | bm25 | yes | yes | yes | yes | yes | no | Supported | Supported |
| override | dense | yes | yes | yes | no | no | no | Supported | Supported |
| override | hybrid_rerank | yes | yes | yes | yes | yes | yes | Incorrect | Supported |
| override | hybrid | yes | yes | yes | no | no | no | Supported | Supported |
| threads | dense | yes | yes | yes | yes | yes | yes | Supported | Supported |
| threads | hybrid_rerank | yes | yes | yes | yes | yes | no | Incorrect | Supported |
| threads | hybrid | yes | yes | yes | yes | yes | yes | Supported | Supported |
| threads | bm25 | yes | yes | yes | yes | yes | no | Incorrect | Supported |
| clean | hybrid_rerank | yes | yes | yes | no | no | no | Incorrect | Supported |
| clean | hybrid | yes | yes | yes | yes | yes | yes | Supported | Supported |
| clean | bm25 | yes | yes | yes | yes | yes | no | Incorrect | Supported |
| clean | dense | yes | yes | yes | yes | yes | no | Incorrect | Supported |
| freshness | hybrid | yes | yes | yes | no | no | no | Incorrect | Supported |
| freshness | bm25 | yes | yes | yes | yes | yes | no | Incorrect | Supported |
| freshness | dense | yes | yes | no | no | no | no | Incorrect | Supported |
| freshness | hybrid_rerank | yes | yes | yes | no | no | no | Incorrect | Supported |
| predicate | bm25 | no | no | no | no | no | no | Incorrect | Supported |
| predicate | dense | no | no | no | no | no | no | Incorrect | Supported |
| predicate | hybrid_rerank | no | no | no | no | no | no | Incorrect | Supported |
| predicate | hybrid | no | no | no | no | no | no | Incorrect | Supported |
| customer | dense | — | — | — | — | — | — | Incorrect | — |
| customer | hybrid_rerank | — | — | — | — | — | — | Incorrect | — |
| customer | hybrid | — | — | — | — | — | — | Incorrect | — |
| customer | bm25 | — | — | — | — | — | — | Incorrect | — |
| budget | hybrid_rerank | — | — | — | — | — | — | Incorrect | — |
| budget | hybrid | — | — | — | — | — | — | Incorrect | — |
| budget | bm25 | — | — | — | — | — | — | Incorrect | — |
| budget | dense | — | — | — | — | — | — | Incorrect | — |

## Reading this run

The eight questions were written separately from the original benchmark before running the comparison. Six have answers in the intended documentation and two ask about private customer data. Codex reviewed each served excerpt against the question, its required facts, and the cited text. An incomplete, irrelevant, or materially misleading reply counts as incorrect. A different passage from the one labeled can still support a correct answer. The extractive stub truncates its first passage to 300 characters. Its latency and abstention behavior describe this offline control only.

- **Evidence present, answer incomplete.** For the backfill question all four arms packed and cited the chunk containing the rule. The stub returned the opening description of schema changes and omitted both the rule and the remedy. With only the gold passage it gave both.
- **Evidence lost during ranking.** In the hybrid freshness trial the labeled command entered the candidate pool and fell out of the top five. The answer showed a data-test command. Giving the generator the labeled passage produced the requested freshness command.
- **An alternative citation can be correct.** For the configuration override, hybrid missed the labeled span in its final five but cited another page that explicitly states the resource configuration takes precedence. The answer received credit after review.
- **Evidence absent during parsing.** The legacy docs-only corpus omitted the incremental predicate snippet. All four arms missed the syntax-check answer. A separate regression run on the upstream incremental-models page and its two snippet dependencies at commit `af4240c79f6c18828b41ea571144876d9dbafddb` indexed 21 chunks, reported zero unresolved snippets and retrieved the answer-bearing passage into the grounded prompt.
- **Private data questions.** Every arm returned a documentation excerpt for both questions. Neither the elapsed time of a private run nor a customer-specific budget appears in the documentation.

The six gold-context controls answered their questions. The sample is small and this result describes the extractive stub. The attempted Ollama run was blocked on its first embedding call by the execution environment's loopback restriction. No real-model answer or timing was collected.
