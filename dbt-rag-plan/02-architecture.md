# M1 — Architecture and contract inventory

Audit the interfaces that later modules need. The existing repository is already
split into ingestion, retrieval, generation, API, and tracing. Use
[ARCHITECTURE.md](../ARCHITECTURE.md) for current behavior and
[backend contracts](../app/AGENTS.md) for durable rules.

| Responsibility | Existing entry point | What to verify |
| --- | --- | --- |
| Data contracts and config | [app/models.py](../app/models.py), [app/config.py](../app/config.py) | Source paths, chunk spans, scores and setting validation |
| Composition | [app/service.py](../app/service.py) | Retrieval and generation use one consistent snapshot |
| Providers | [app/providers.py](../app/providers.py) | Provider identity, timeouts and test doubles |
| Ingestion and index publication | [app/ingestion/](../app/ingestion/), [app/retrieval/store.py](../app/retrieval/store.py) | Publish vectors and manifest atomically |
| Retrieval and reranking | [app/retrieval/pipeline.py](../app/retrieval/pipeline.py) | Preserve the four evaluation arms, scores and rank order |
| Context, answers and citations | [app/generation/generator.py](../app/generation/generator.py) | Preserve citation mapping and API-visible outcomes |
| Tracing and evaluation | [app/observability/](../app/observability/), [eval/compare.py](../eval/compare.py) | Check what stages and costs can be observed |
| User entry points | [app/api/](../app/api/), [scripts/ingest_cli.py](../scripts/ingest_cli.py), [web/](../web/) | Preserve CLI and API contracts |

Record any interface gap alongside the later module that needs it. Make targeted refactors in separate changes and verify deterministic parity before changing behavior. If the inventory finds adequate contracts, close M1 with that finding. Preserve the existing package and entry points.

## Acceptance

Record the modules inspected, the test or fixture for each interface in scope, and the justified follow-up changes. If a refactor is needed, demonstrate equivalent candidate ordering and prompt context, document tie handling, and pass the relevant offline regressions. Use the pre-change commit as the rollback point.
