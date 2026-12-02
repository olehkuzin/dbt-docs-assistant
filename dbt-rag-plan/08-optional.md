# M7 — Conditional experiments and intentional non-actions

| Feature | Trigger | Action / reason not to act now |
|---|---|---|
| Larger embeddings | Candidate recall remains low after ingestion fixes | Compare small vs larger on same corpus; memory/latency cost |
| Adaptive routing/weighted RRF | Stable differences by query category | Validate against fixed hybrid; avoid router errors |
| Multi-query/decomposition | Multi-evidence questions fail with single query | Bounded expansion; preserve original query |
| Corrective retrieval | Recoverable insufficient evidence cases | One/two retries within budget; cannot recover absent source |
| Parent-child/MMR | Context loses section or repeats near-duplicates | Compare with budgeted top-5 |
| ColBERT/SPLADE | Persistent hard retrieval failures | Research branch only; index/runtime overhead |
| Qdrant/Redis | Measured storage/filter/concurrency/cache bottleneck | Keep current storage until needed |
| Fine-tuning | Sufficient clean labels and hard negatives, stable baseline | Defer; avoid training/test leakage and maintenance cost |
| dbt artifacts/lineage | Product scope explicitly includes private projects | Separate authorized read-only tools, project/version isolation; exact graph traversal before graph DB |
| Multi-agent/LangGraph | Proven orchestration complexity | Simple bounded Python pipeline first |
| Frontend rewrite/Kubernetes | Explicit product/scale requirement | Not required for RAG quality |

Every experiment must state hypothesis, baseline, one changed variable, validation set, cost limit, promotion criteria, result and decision. Do not implement all options automatically. Document negative results. No production dbt command execution or private data access without explicit authorization.
