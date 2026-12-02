# dbt RAG modernization plan

Start at the repository [AGENTS.md](../AGENTS.md) and the [development workflow](../docs/development.md). This plan applies to the docs-only RAG and its existing Ollama workflow. Use the current service, commands, and tests for implementation details.

## Order and status

| Module | Scope | Status |
| --- | --- | --- |
| [M0 · Baseline](01-baseline.md) | Rerun the four retrieval arms on pinned docs with snippets | Passed on the full pinned corpus with Ollama |
| [M1 · Architecture](02-architecture.md) | Confirm existing module contracts and refactor only where needed | Next. Inventory existing interfaces |
| [M2 · Evaluation](03-evaluation.md) | Alternative evidence sets, broader labels, and promotion criteria | Passage diagnostics and gold-context controls exist |
| [M3 · Ingestion](04-ingestion.md) | Validate source-to-index coverage | Predicate verified on the full corpus. Six unrelated unresolved references remain |
| [M4 · Retrieval](05-retrieval.md) | Diagnose retrieval failures and choose experiments | Hybrid is incumbent. Neural reranking depends on validation evidence |
| [M5 · Context and answers](06-context-generation.md) | Measure context loss, scope, and factual support | Existing context packing and citation validation are controls |
| [M6 · Release](07-release.md) | Evaluate the frozen pipeline and document rollback | Pending |
| [M7 · Optional](08-optional.md) | Run only the experiments whose triggers are met | Deferred |

Use the [decision register](00-decisions.md) for required work and experiment triggers. The historical eight questions are regression cases. A larger validation set is needed to choose a retrieval default confidently.

## Start the next task

> Execute M1 only. Use the existing architecture and the recorded M0 baseline. Inventory the contracts that M2 needs, identify tests that cover them, and propose changes only for concrete interface gaps.

After each module, update its status with the evidence, unverified gates, and next eligible task. [Plan-specific rules](AGENTS.md)
