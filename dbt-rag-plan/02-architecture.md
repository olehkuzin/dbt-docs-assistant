# M1 — Architecture, contracts and migration policy

## Objective

Inventory current contracts and define the target modular monolith before implementation. This document and the [target structure](02a-target-structure.md) deliver D17. D22 and D63 record contract evidence and the parity recipe for later changes.

## Current repository state

The `app/` package already separates ingestion, retrieval, generation, API and tracing. Shared models, configuration, providers and composition are flat modules. The service builds an immutable vector/BM25 reader per generation and passes ranked chunks to a generator that also packs the prompt. Evaluation calls application boundaries and the workbench uses the existing HTTP API and offline eval subprocess. See [implemented architecture](../ARCHITECTURE.md).

## Relevant existing files and contracts

| Responsibility | Existing entry point and contract | Evidence or open verification |
|---|---|---|
| Data and configuration | [`Chunk`, `ScoredChunk`, `ParsedDocument`, `embedding_text`](../app/models.py), [`Settings` and ingestion fingerprint](../app/config.py#L24-L125). Cleaned spans, source paths, score and dimension metadata, validated limits | [Ingestion fixtures](../tests/test_ingestion.py#L40-L103), [exact offsets](../tests/test_hardening.py#L249-L255), settings and provider-switch tests |
| Composition | [`Service` snapshot refresh](../app/service.py#L99-L141) and [request flow](../app/service.py#L167-L267). One reader for ranking and generation inputs | [Concurrent readers and mixed workers](../tests/test_retrieval.py#L246-L316). Retain request-level parity including source/citation mapping |
| Providers | [`Embedder`, `LLMClient`, `Reranker` and factories](../app/providers.py). Bounded local/hosted adapters and deterministic offline doubles | [Ollama tests](../tests/test_ollama.py) and [OpenRouter tests](../tests/test_providers.py). Hosted account/runtime and live Qdrant require independent evidence |
| Ingestion and index | [`Ingestor.run`](../app/ingestion/indexer.py#L86-L127), [snapshot/load/save and Qdrant](../app/retrieval/store.py). Stages vectors and manifest, grants quarantine to the writer, and publishes the remote collection before switching the pointer | [Mid-ingest failure and snippet fixtures](../tests/test_ingestion.py#L274-L347), [local/remote hardening](../tests/test_hardening.py#L407-L462), [reader quarantine regression](../tests/test_hardening.py#L549-L565) |
| Retrieval and reranking | [`Retriever.retrieve`](../app/retrieval/pipeline.py#L72-L118), [BM25 and RRF](../app/retrieval/hybrid.py#L80-L187), four [comparison arms](../eval/compare.py#L130-L174). Filters are applied before branch cutoffs | [Ranking, filters and toggles](../tests/test_retrieval.py), [BM25 skips embeddings](../tests/test_comparison.py#L27-L34). Align branch/rerank-pool reporting and exercise ties in M4 |
| Context, answers and citations | [`build_prompt`, `parse_response`, `Generator.generate`](../app/generation/generator.py). Ordered UTF-8-byte packing, exact aliases, structured validation, mode-specific recovery, four outcomes | [Budget](../tests/test_hardening.py#L223-L235), [grounded](../tests/test_grounded_generation.py) and [repair](../tests/test_generation_repair.py). Semantic support is a distinct, missing capability |
| Tracing and evaluation | [`TraceRecord` and `Tracer`](../app/observability/tracing.py#L24-L123), [`compare.py`](../eval/compare.py) and [`run_eval.py`](../eval/run_eval.py). Coarse timings, usage and passage diagnostics | [Evaluation fixtures](../tests/test_eval.py), [comparison](../tests/test_comparison.py), [redaction and bounded retention](../tests/test_hardening.py#L342-L360). Finer stage and call attribution is an M2/M4/M5 gap |
| User entry points | [Routes and schemas](../app/api/), [application mounts](../app/main.py), [CLI](../scripts/ingest_cli.py), [frontend client](../web/src/api.ts) and [types](../web/src/types.ts). Original paths and `/api` aliases, workbench at `/app/` when built | [API](../tests/test_api.py), [workbench](../tests/test_workbench.py), [frontend](../web/src/App.test.tsx) and [CI wheel/build checks](../.github/workflows/ci.yml) |

### External compatibility checklist

| Entry point | Contract to preserve |
|---|---|
| `GET /health`, `GET /ready` | Liveness independent of index and provider availability. Readiness reports 503 on missing or incompatible setup and avoids inference |
| `POST /ask`, `GET /sources/{chunk_id}`, `GET /workspace` | Query or admin credential. Request schema, top-k and history limits, prompt mode rules, citations and reference aliases. Source lookup uses the currently active index and can return 404 after a generation change |
| `POST /ingest`, `GET /traces`, `GET /evaluations`, `GET /evaluations/run`, `POST /evaluations/run` | Admin credential, bounded trace/report data, offline evaluation process and 202 on job launch |
| HTTP outcomes | Existing in-band answer statuses and empty rejected text. HTTP 429 on exhausted query capacity/quota, 504 on deadline and 502 on query execution failure |
| API aliases and assets | Both original routes and `/api` aliases. Built workbench at `/app/`. Local Vite proxy and existing browser credential boundaries |
| CLI and eval | `rag-ingest` and `python -m scripts.ingest_cli` with ingest/ask flags and return behavior. `make run-local`, `eval.run_eval` and `eval.compare` retain invocations and report compatibility |

See [query and ingest routes](../app/api/routes.py), [admin/workspace routes](../app/api/workbench.py), [schemas](../app/api/schemas.py), [mounts](../app/main.py), and the [CLI](../scripts/ingest_cli.py).

### Audit classification

- **Implemented, verified locally** Structure-aware Markdown, code fence integrity, cleaned offsets, enrichment, local publication and concurrency, BM25/Dense/Hybrid/RRF/lexical arms, byte budgeting, JSON-output and mode-specific citation behavior, API authorization and outcome mapping, redaction, the workbench and deterministic evaluation. Backend and frontend fixtures passed in this review. Their scope is defined in [M0](01-baseline.md) and the evidence above.
- **Implemented, with adequacy still to measure** Full-corpus include coverage, rank and context loss by stage, input budget compatibility across actual model templates and repair prompts, multilingual support, and reliability/load under representative deployment.
- **Partial** Corpus accounting exists, but paths and reasons for all misses and a required-evidence release gate are absent. Trace stage counts, coarse timings and provider usage exist, with incomplete per-stage costs. Evaluation has passage labels and oracle controls, but the broader reviewed split and alternative evidence-set schema are missing.
- **Missing** The neural scorer implementation and semantic verifier. Each has a mandatory experimental gate (D10, D15). Context selection is inline in the generator. D12 establishes an independent boundary.
- **Documented and verified at narrower scope** CI describes installed-wheel, locked dependency audit, Docker and live Qdrant jobs. The workflow and Qdrant probe are present. This review exercised mocked adapters and offline tests. It did not establish a fresh CI, Docker, hosted or live Qdrant result. Hosted readiness checks key presence, leaving account credit outside readiness.

## Dependencies and prerequisites

Use M0 artifacts, the applicable [backend](../app/AGENTS.md), [eval](../eval/AGENTS.md) and [frontend](../web/AGENTS.md) guides, and the normal tests. Read the decision register before assigning an interface gap to a milestone.

## Mandatory actions

Deliver the [actual tree, target tree, mapping, module contracts and diagrams](02a-target-structure.md) under D17. For D22 and D63 record the existing contract fixtures and any uncovered edge. The consuming milestones own the structural work. M2 extends the benchmark, M3 adds audit capabilities, M4 trials reranking, and M5 extracts context and trials verification.

## Mandatory experiments

None in M1. D10 and D15 use existing interfaces as controls before testing candidate behavior.

## Components to preserve

Keep the `app/` package, `Service` composition root, both API mounts, React, CLI, provider interfaces, archive consistency, coordination and current evaluation entry points (D05–D09, D13–D14, D18–D20).

## Conditional actions and activation criteria

D23 authorizes a structural proposal only after documenting a specific obstacle, ownership change and parity fixture. Move directly affected responsibilities and callers in one reviewable change. Behavior changes belong in a subsequent change. The [optional extended structure](02a-target-structure.md#optional-extended-structure) records allowable placements.

## Explicit non-actions

No production change is needed for M1 closure. Preserve current public contracts and package layout. Exclude new stores, service splits, blanket package extraction and a parallel implementation (D23, D54–D58).

## Current-to-target replacement mapping

Use the [authoritative mapping](02a-target-structure.md#current-to-target-migration-mapping). Existing ingestion/retrieval/API/provider ownership stays in place. Move the packing loop and context rendering to `app/context.py` in M5. Trial neural scoring and semantic verification in their dedicated modules.

## Proposed implementation sequence

1. Capture interfaces, current code paths and fixtures. Freeze this architecture record (D17, D22).
2. M2 extends labels, attribution and run capture. M3 validates corpus releases through isolated publication (D02–D04, D21).
3. M4 extends retrieval diagnostics and evaluates the neural adapter. M5 first extracts context with parity, then independently trials semantic verification (D10, D12, D15, D21).
4. M6 freezes approved configuration, tests end-to-end equivalence and validates release/rollback (D16).
5. For any D23 move, resolve the specific gap and approve the changed mapping before editing, add a deterministic before/after fixture, move code, then migrate callers or retain a proven import alias. Remove duplicate authority.

## Tests and evaluation methodology

D63 parity uses a pinned fixture and fake provider responses. Compare ordered branch candidates, pre/post-fusion ranks and scores, equal-score ordering, filtered and empty lists, exact prompt bytes, packed IDs and aliases, returned citation fields, status, response shape and expected call/repair counts. Check CLI outputs and exceptions for affected paths. Ignore elapsed time and trace identifiers in exact parity. Run normal entry-point tests and keep the prior archive readable.

## Acceptance criteria

M1 closes when the target tree, ownership and current-to-target mapping cover all inspected interfaces, the milestones and dependency rules agree, each important guarantee has code and a test or an explicit verification gap, and the parity recipe is executable. A production refactor is only accepted after its separate parity gate.

## Compatibility and security requirements

Dependencies flow inward as defined in the [target contracts](02a-target-structure.md#module-ownership-and-contracts). Keep externally visible paths, schemas, statuses, build commands, settings and defaults compatible. Use a documented decision, migration of callers, and tests for a necessary contract change. Preserve deadlines, auth boundaries, content redaction, and one generation per request (D18–D20, D22).

## Rollback strategy

Revert any structural move independently of the algorithm change. Existing indexes and model choices remain valid after parity moves. D18 governs rollback for later schema or provider changes.

## Required completion report

List the code revision, areas inspected, architecture and mapping deliverables, test commands and results, verification gaps, proposal or non-action for each structural boundary, rollback point, and next milestone (D17, D22, D63).

### Planning audit completion

Completed against `e8a8f91`. The documented boundaries and mapping satisfy D17. D22 and D63 record inspected tests, an executable parity recipe and current verification limits. The backend suite, frontend checks and offline smoke passed. The pinned four-arm repeat is recorded in [M0](01-baseline.md#planning-audit-repeat). No production files or public contracts changed. Hosted, live Qdrant and deployment checks remain release verification work. M2 is the next eligible implementation milestone.
