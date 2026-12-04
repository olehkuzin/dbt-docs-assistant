# dbt RAG modernization plan

The project remains a docs-only modular monolith with the existing API, CLI, React workbench, Ollama and OpenRouter, and local/Qdrant storage. Optimize for supported, complete answers and measurable retrieval quality at an operationally acceptable cost.

Use the [repository instructions](../AGENTS.md) and [development workflow](../docs/development.md). The [decision register](00-decisions.md) is authoritative for priorities. The [target structure](02a-target-structure.md) owns proposed file placement, responsibilities, dependencies and migration mapping. The [root architecture](../ARCHITECTURE.md) describes implemented behavior. [Plan instructions](AGENTS.md) define milestone execution and reporting.

## Roadmap and checkpoints

| Milestone | Required inputs | Affected modules and outputs | Required work | Conditional work | Completion gate and rollback point |
|---|---|---|---|---|---|
| [M0 · Baseline](01-baseline.md) | Repository, pinned docs, eight regression cases, local model availability | `eval/` and scratch corpus/index. Historical and refreshed reports with run identities | D01 audit and comparable repeat where available. Retain D13 provider baseline | Offline or subset control with explicit live blockers | Corrected predicate evidence cited in the serving arm and reports preserved. Rollback to prior artifacts. Historical full run and planning repeat recorded |
| [M1 · Architecture](02-architecture.md) | M0 and actual implementation | Plan inventory, [target structure](02a-target-structure.md), contract tests and parity recipe | D17, D22, D63 | D23 extraction only with a documented need | Ownership, mapping, compatibility and dependency rules complete. Rollback to pre-move commit. This planning revision closes specification work |
| [M2 · Evaluation](03-evaluation.md) | M1, M0 controls, pinned source and reviewers | `eval/compare.py`, benchmark, report and earliest diagnostics. ~100 reviewed questions | D02, D03, D21 | D62 larger benchmark when evidence needs it | Completed with legacy parity, provenance and metric fixtures, and 100 independently reviewed labels. Retain existing runner/reports and protect the final split |
| [M3 · Ingestion](04-ingestion.md) | M2 evidence labels/schema and pinned corpus | `app/ingestion/`, audit mode and isolated index | D04 coverage, D05 and D18 retention | D27–D30, D61 under their own triggers | Required spans and source provenance, include dispositions and atomicity tests. Prior corpus/config/index generation |
| [M4 · Retrieval](05-retrieval.md) | M2 paired gate, M3 audited index, four controls | `app/retrieval/`, local scorer adapter, diagnostics and validated disposition | D06–D11, D21, including the neural trial | D25 or D64 promotion and measured retrieval variations | Four arms, loss attribution, scorer contract and paired trial. Revert to Hybrid/config with original index |
| [M5 · Context and generation](06-context-generation.md) | M2 review labels, M3 provenance, frozen M4 retrieval | `app/context.py`, generator and verifier, claim/context reports | D12, D14–D15, D21, including the semantic trial | D24, D26 and case-driven context/retrieval changes | Prompt parity, safe budgets, reviewed claim and answer results. Disable trial or revert isolated extraction |
| [M6 · Release](07-release.md) | M0–M5 artifacts, approved gates/configuration, protected final split | Existing delivery, operational docs, release comparison and rollback drill | D16, D18–D22 | Ship approved D24, D25 or D64 candidates only when eligible | Frozen end-to-end/operational gates and ship or hold decision. Prior validated release set |
| [Optional work](08-optional.md) | Owning milestone's controls and documented trigger | Narrow experiment in the existing owner | Shared validation and reporting for activated work | Per-ID activation only | Document disposition and preserve incumbent control and flags |

Keep behavior-preserving changes separate from algorithmic changes. When an existing capability passes its gate, close the action with evidence. Mandatory experiments require candidate implementation and measured evaluation. An unavailable runtime leaves the measurement gate open, and an inconclusive trial leaves the incumbent active. Historical cases continue to run as regressions throughout.

## Next implementation milestone

Execute **M3 only**. Use the approved development and validation evidence to audit the pinned corpus, classify unresolved includes, and check required spans on an isolated candidate index before activation. Keep the protected final test split reserved for M6. Retrieval and semantic verification have their own later gates.
