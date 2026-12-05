# Target architecture and repository structure

This document specifies ownership and file placement for the docs-only modular monolith. See the [decision register](00-decisions.md) for priorities and [M1](02-architecture.md) for migration and compatibility gates. [ARCHITECTURE.md](../ARCHITECTURE.md) describes the implementation.

## Current repository tree

Generated from `git ls-tree -r --name-only e8a8f91`, restricted to tracked application, evaluation, tests, tooling, documentation and frontend source. Static font assets, generated outputs and dependency directories are omitted. The repository is named `dbt-docs-assistant` on GitHub and checked out as `rag-service`.

```text
dbt-docs-assistant/
├── .github/
│   └── workflows/
│       └── ci.yml
├── app/
│   ├── api/
│   │   ├── __init__.py
│   │   ├── middleware.py
│   │   ├── routes.py
│   │   ├── schemas.py
│   │   └── workbench.py
│   ├── generation/
│   │   ├── __init__.py
│   │   └── generator.py
│   ├── ingestion/
│   │   ├── __init__.py
│   │   ├── chunker.py
│   │   ├── indexer.py
│   │   ├── manifest.py
│   │   ├── parser.py
│   │   └── quality.py
│   ├── observability/
│   │   ├── __init__.py
│   │   └── tracing.py
│   ├── retrieval/
│   │   ├── __init__.py
│   │   ├── hybrid.py
│   │   ├── pipeline.py
│   │   └── store.py
│   ├── AGENTS.md
│   ├── __init__.py
│   ├── config.py
│   ├── locking.py
│   ├── main.py
│   ├── models.py
│   ├── providers.py
│   ├── service.py
│   └── workbench.py
├── dbt-rag-plan/
│   ├── 00-decisions.md
│   ├── 01-baseline.md
│   ├── 02-architecture.md
│   ├── 03-evaluation.md
│   ├── 04-ingestion.md
│   ├── 05-retrieval.md
│   ├── 06-context-generation.md
│   ├── 07-release.md
│   ├── 08-optional.md
│   ├── AGENTS.md
│   └── README.md
├── docs/
│   ├── development.md
│   ├── heldout-offline.md
│   └── provider-migration.md
├── eval/
│   ├── smoke_corpus/
│   │   ├── models.md
│   │   └── tests.md
│   ├── AGENTS.md
│   ├── __init__.py
│   ├── compare.py
│   ├── dataset.jsonl
│   ├── heldout.jsonl
│   ├── run_eval.py
│   └── smoke_dataset.jsonl
├── scripts/
│   ├── __init__.py
│   ├── check_qdrant.py
│   ├── fetch_corpus.sh
│   ├── ingest_cli.py
│   ├── publish_corpus.py
│   └── run_local.py
├── tests/
│   ├── __init__.py
│   ├── conftest.py
│   ├── test_api.py
│   ├── test_comparison.py
│   ├── test_eval.py
│   ├── test_generation.py
│   ├── test_generation_repair.py
│   ├── test_grounded_generation.py
│   ├── test_hardening.py
│   ├── test_ingestion.py
│   ├── test_ollama.py
│   ├── test_providers.py
│   ├── test_retrieval.py
│   ├── test_run_local.py
│   └── test_workbench.py
├── web/
│   ├── src/
│   │   ├── components/
│   │   │   ├── Common.tsx
│   │   │   ├── Icon.tsx
│   │   │   ├── Markdown.tsx
│   │   │   └── SourceDialog.tsx
│   │   ├── pages/
│   │   │   ├── AskPage.tsx
│   │   │   ├── EvaluationPage.tsx
│   │   │   ├── IndexPage.tsx
│   │   │   └── TracesPage.tsx
│   │   ├── App.test.tsx
│   │   ├── App.tsx
│   │   ├── api.test.ts
│   │   ├── api.ts
│   │   ├── chat.test.ts
│   │   ├── chat.ts
│   │   ├── fonts.css
│   │   ├── local-proxy.test.ts
│   │   ├── main.tsx
│   │   ├── styles.css
│   │   └── types.ts
│   ├── AGENTS.md
│   ├── README.md
│   ├── index.html
│   ├── local-proxy.ts
│   ├── package-lock.json
│   ├── package.json
│   ├── tsconfig.json
│   └── vite.config.ts
├── AGENTS.md
├── ARCHITECTURE.md
├── CLAUDE.md
├── Dockerfile
├── Makefile
├── README.md
├── docker-compose.yml
├── pyproject.toml
└── uv.lock
```

## Minimum target tree

Each item carries a file-placement status. Required experimental modules are part of the implementation specification and remain disabled in serving unless promoted. Unlisted files in a retained subtree keep their current location.

- **R** — Existing and retained
- **M** — Existing and modified
- **N** — New and required
- **C** — Conditional extraction
- **D** — Deferred

```text
dbt-docs-assistant/ [M]
├── app/ [M]
│   ├── api/ [R]
│   │   ├── middleware.py [R]
│   │   ├── routes.py [R]
│   │   ├── schemas.py [R]
│   │   └── workbench.py [R]
│   ├── config.py [R]
│   ├── context.py [N, M5 parity extraction]
│   ├── generation/ [M]
│   │   ├── generator.py [M]
│   │   └── verification.py [N, M5 experiment]
│   ├── ingestion/ [M]
│   │   ├── chunker.py [R]
│   │   ├── indexer.py [M]
│   │   ├── manifest.py [R]
│   │   ├── parser.py [M]
│   │   └── quality.py [M]
│   ├── locking.py [R]
│   ├── main.py [R]
│   ├── models.py [R]
│   ├── observability/ [M]
│   │   └── tracing.py [M]
│   ├── providers.py [R]
│   ├── reranker.py [N, M4 experiment adapter]
│   ├── retrieval/ [M]
│   │   ├── hybrid.py [R]
│   │   ├── pipeline.py [M]
│   │   └── store.py [R]
│   └── service.py [M]
├── docs/ [M, release documentation]
├── eval/ [M]
│   ├── benchmark.py [N]
│   ├── benchmark_dev.jsonl [N]
│   ├── benchmark_validation.jsonl [N]
│   ├── benchmark_test.jsonl [N, maintainer-controlled artifact]
│   ├── compare.py [M]
│   ├── ingestion.py [N, D04 candidate archive audit]
│   ├── ingestion_gaps.json [N, D04 pinned missing include dispositions]
│   ├── manifest.py [N, D02 capture and replay validation]
│   ├── metrics.py [N, D23 M2 comparison and review summaries]
│   ├── run_eval.py [R]
│   ├── dataset.jsonl [R]
│   ├── heldout.jsonl [R]
│   ├── smoke_corpus/ [R]
│   └── smoke_dataset.jsonl [R]
├── scripts/ [R]
├── tests/ [M, extend nearest tests and add direct boundary fixtures]
├── web/ [R]
├── .github/workflows/ci.yml [R]
├── Makefile, Dockerfile, docker-compose.yml [R]
├── pyproject.toml, uv.lock, web/package-lock.json [R]
└── dbt-rag-plan/ [M]
```

Package initializers stay in place. A future approved runtime dependency uses a pinned, isolated experiment environment first. Any shipped dependency requires a deliberate packaging decision and synchronized locks under M6. The test benchmark name is the handoff contract. A custodian can supply it from a protected artifact with a recorded digest.

### Optional extended structure

D23 covers responsibility extraction. Use the existing implementation until the associated trigger is documented. Prefer the smallest cohesive move with one authoritative implementation.

| Proposed placement | Status | Activation or reason |
|---|---|---|
| `app/core/`, `core/models.py`, `core/config.py`, `core/protocols.py` | Deferred | Domain records and settings already have stable homes. Protocols are small and have identifiable owners. D58 excludes a package relocation |
| `app/providers/`, `providers/ollama.py`, `providers/openrouter.py`, `providers/transport.py` | Conditional extraction | Only when provider-specific churn or transport isolation repeatedly impedes independent tests. Migrate the flat module as one coordinated change and preserve required imports via the package initializer |
| `app/providers/reranker.py`, `app/retrieval/rerankers/`, `rerankers/lexical.py`, `rerankers/neural.py` | Deferred | The M4 adapter has one home in `app/reranker.py`. The current lexical implementation and protocol remain in `app/providers.py` |
| `app/retrieval/bm25.py`, `app/retrieval/fusion.py` | Conditional extraction | Split only if independently changing sparse or fusion algorithms makes `hybrid.py` a concrete test or ownership obstacle |
| `app/retrieval/dense.py` | Deferred | Dense search is already owned by `Retriever`, `Embedder` and `VectorStore`. A wrapper would duplicate the boundary |
| `app/context/builder.py`, `app/context/budget.py`, `app/context/selection.py` and parent package | Conditional extraction | Use `context.py` first. D26 or multiple promoted selectors may later justify a package if policies genuinely diverge |
| `app/generation/prompts.py`, `app/generation/citations.py`, `app/generation/abstention.py` | Conditional extraction | Keep prompt framing, parsing, repair and result semantics together until mode changes show a testability gap. Move a cohesive responsibility and its callers in one parity change |
| `src/dbt_rag/`, new persistence service or deployment packages | Deferred | D54–D58 preserve the monolith, storage, workbench and packaging |

### M2 evaluation module decision

D02 and D23 scope two evaluator-only modules. Capture and exact replay validation must run before the first trial and be testable independently of inference, so they live in `eval/manifest.py`. The comparison and reviewed-report entry points consume the same outcome classifier and summary computation in `eval/metrics.py`. `eval.compare` retains its CLI, takes the application snapshots through existing contracts and orchestrates datasets, trials and reports. The historical evaluator and serving imports stay independent of these modules.

## Current-to-target migration mapping

| Existing file or symbol | Target location | Decision | Reason | Migration milestone | Validation |
|---|---|---|---|---|---|
| [`app/models.py`](../app/models.py) `Chunk`, `ScoredChunk`, `ParsedDocument`, `embedding_text` | Same | D05, D18 | Domain payloads and shared indexing representation have one owner | M1, M3 | Payload round trip, cleaned slice, contextual text parity |
| [`app/config.py`](../app/config.py) `Settings`, loaders, fingerprint | Same. Add only settings required by a promoted mode | D02, D13, D18, D24, D25 | Preserve env, defaults and archive compatibility | M1, M6 | Config range and environment precedence, migration/readiness |
| [`app/providers.py`](../app/providers.py) `Embedder`, `LLMClient`, `Reranker`, concrete providers, bounded transport | Same. New local neural implementation in `app/reranker.py` | D10, D13, D23 | Reuse the contract and isolate optional runtime | M4 | Mocked transports, aligned score contract, malformed/timeout cases |
| [`app/service.py`](../app/service.py) `Service`, `_reader`, `_ask` | Same composition root and snapshot owner. Extend observation and inject approved strategies here | D17–D19, D21, D24–D25 | One owner for construction, request admission and coherent readers | M4–M6 | Concurrent index change, worker failure and lifecycle tests |
| [`app/retrieval/hybrid.py`](../app/retrieval/hybrid.py) `BM25Index`, `tokenize`, `reciprocal_rank_fusion` | Same | D06, D08, D11 | Existing cohesive lexical and fusion primitives | M4 | Identifier, filter, exact score and tie parity |
| [`app/retrieval/pipeline.py`](../app/retrieval/pipeline.py) `Retriever`, configs and results | Same. Add bounded diagnostics and experimental dispatch via the scorer contract | D10–D11, D21 | Pipeline owns cutoffs, ordering and diagnostics | M4 | Branch order, fused order, rerank pool, fallback and final ranks |
| [`app/retrieval/store.py`](../app/retrieval/store.py) `LocalVectorStore`, `QdrantVectorStore` | Same | D18 | Archive, remote collection and snapshot semantics are coupled | M3, M6 | Writer-only quarantine, staged upload, concurrent snapshot parity |
| [`app/generation/generator.py`](../app/generation/generator.py) `build_context`, selection loop | `app/context.py` owns formatting and pure packing. Existing helper import remains an alias while callers use it | D12 | Selection and evidence provenance independent of inference | M5 | Exact prompt bytes, selected IDs, refs and empty-budget path |
| [`app/generation/generator.py`](../app/generation/generator.py) `build_prompt`, `parse_response`, `Generator`, `GenerationResult` | Same. Trial claim checks in `app/generation/verification.py` | D14–D15, D24 | Separate traceability and semantic decisions while preserving results | M5 | Grounded/strict fixtures and annotated claim tests |
| [`app/ingestion/`](../app/ingestion/) parser, chunker, indexer, manifest, quality | Same. Extend parser diagnostics, ingestion accounting and quality audit in place | D04–D05, D18 | Evidence coverage gap has a clear owner | M3 | Full pinned inventory, transactional failure tests, offset and snippet fixtures |
| [`app/observability/`](../app/observability/) `TraceRecord`, `Tracer` | Same. Extend bounded default-redacted diagnostics | D21 | Measurements share current operational contract | M2, M4–M6 | Redaction, missing metrics, retention and failure isolation |
| [`app/api/`](../app/api/) schemas, routes, middleware and workbench routes | Same | D19–D20, D22 | Stable API mounts and workbench integration | M1, M6 | Route/auth/alias parity and web types |
| [`eval/`](../eval/) `run_eval`, `compare`, reports and datasets | Existing commands and fixtures. Add typed labels in `eval/benchmark.py`, capture/replay in `eval/manifest.py`, and shared run/review summaries in `eval/metrics.py` | D01–D03, D21, D23 | Extend existing controls and readers | M2 | Compatibility, leak checks, multiple evidence sets and nonzero error exits |
| [`eval/ingestion.py`](../eval/ingestion.py), [`eval/ingestion_gaps.json`](../eval/ingestion_gaps.json) | Read-only corpus inventory and archive coverage audit through `eval.compare --audit-ingestion` | D04 | Reuse parsing, chunk quality checks and the versioned label resolver | M3 | Reconcile source and archive, prove exact include origins and reject missing required spans |
| [`app/locking.py`](../app/locking.py), [`app/main.py`](../app/main.py), [`app/workbench.py`](../app/workbench.py), [`scripts/`](../scripts/), [`web/`](../web/) | Same | D18–D20, D22 | Retain entry points and process boundaries | M1, M6 | Lease and job tests, CLI wheel and frontend checks |

## Module ownership and contracts

Interfaces below identify existing contracts and the intended internal boundaries. Only the API, installed CLI and documented commands are external contracts. Preserve inspected internal imports where active callers rely on them and migrate all other internal call sites together.

| Owner | Purpose, public interfaces, inputs and outputs | Allowed dependencies and exclusions | Error owner and required tests |
|---|---|---|---|
| `app/models.py` | Domain records, chunk payload codec and source-derived `embedding_text(Chunk) → str`. Holds cleaned spans, document paths and scores | Standard library. No service, providers or API | Payload validation at load with store. Test legacy payloads, round trip and exact slices |
| `app/config.py` | Typed `Settings`, dotenv precedence, range checks and ingestion fingerprint from embedding and chunk configuration | Settings and standard libraries. No provider calls, index writes or API | Reject invalid settings early. Test env precedence, secret handling and fingerprint changes |
| `app/providers.py` | Factories, `Embedder` text-to-vectors, `LLMClient` prompt-to-text/usage, `Reranker` aligned scores, lexical implementation and transport | Configured values, numeric/HTTP libraries and operation deadline helpers. No retrieval pipeline, context, parsing or eval decisions | Normalize or reject upstream results with typed failures and bounded retries. Test local and hosted mocked contracts, shapes, usage and timeouts |
| `app/reranker.py` (experiment) | Local model adapter for `Reranker`. Ordered query/passage pairs in, one finite ranking score per passage out | Protocol and deadline helpers, pinned optional inference runtime. No store, fusion, model-server API wiring in retrieval, or generator | Signal timeout, unavailable runtime or invalid batch. Retrieval owns fallback. Test alignment, truncation policy, tie inputs, timeout and missing runtime |
| `app/ingestion/` | `parse_file` / `discover_docs`, code-safe `chunk_document`, `check_chunks`, `Manifest` / `DocRecord`, `Ingestor.run`. Source tree to cleaned documents, chunks, audited coverage and transactional update stats | Domain/config, provider protocol, store adapter and locks. Parser reuses the fence helper. No chat, API, eval grading or query orchestration | Parser rejects unsafe includes. Ingestor owns failure before publication and accounting. Test snippets, source spans, quality, incremental/full ingest and rollback |
| `app/retrieval/store.py` | `VectorStore` search/write contract, immutable local snapshots and Qdrant generation binding. Vectors/chunks out of and into a generation | Models, the leaf `DocRecord` codec in `ingestion/manifest.py`, NumPy, filesystem and Qdrant transport. No ingestion orchestration, prompt, provider embeddings or eval | Validate archive, report read-only recovery state, publish or fail before pointer change. Test mixed workers, remote count and failed uploads |
| `app/retrieval/hybrid.py`, `pipeline.py` | BM25 and equal RRF primitives. `retrieve(query, config, doc_ids) → RetrievalResult`, scores, ranks and diagnostics | Config/domain, store, embedding and scoring protocols. No runtime-specific model imports, verifier or rendering | Bound retrieval and optional scorer failure. Preserve base retrieval error. Test filters, empty results, ranks, ties and fallback |
| `app/context.py` | Pure `build_context` and `pack_context`. Ordered scored candidates, byte budget and prompt renderer in. Selected chunks, rendered messages, alias lookup and bounded selection diagnostics out | Domain models and standard library. Renderer supplied by caller. No generation, provider, API or store dependency | Omit oversize chunks without cutting, validate alias and input bounds, surface empty selection or invalid input distinctly. Test UTF-8, gaps, history, code and exact bytes |
| `app/generation/generator.py` | `Generator.generate`, `build_prompt`, `parse_response`, `GenerationResult` and `Citation`. Owns prompt framing, inference, schema, citation recovery and public outcome semantics | Config/domain, `LLMClient`, context, the existing pure code-safe block splitter and any explicitly injected verifier. No ingestion orchestration, storage, retrieval retries, HTTP or eval implementation | Provider failures propagate, invalid result becomes generation failure, empty evidence abstains. Test modes, recovery, injection, translation and status mapping |
| `app/generation/verification.py` (experiment) | Claim extraction, question scope, exact evidence linkage and support/contradiction verdicts. Validated answer plus packed source aliases in, claim verdicts, certainty and resource data out | Domain/context types and injected scorer/client. No index reads, private data, API control or citation validator duplication | Mark verifier errors and uncertainty explicitly. Generator owns response policy after promotion. Test atomic claims, negation, scope, joint evidence, uncertainty and failure |
| `app/observability/tracing.py` | `TraceRecord`, `Tracer.record/recent/stats`. Bounded request diagnostics and redacted persistence | Standard library and locks. No inference, grading or serving decisions | Telemetry errors remain nonfatal. Keep protected prompt content redacted by default. Test rotation, redaction, failures and old report fields |
| `app/locking.py` and `app/service.py` | `process_lock`, deadline and lease coordination. `Service` builds providers, stores, retrievers and generator, owns ingest, ask, readiness, shutdown and one reader generation per request | Locking stays a leaf. Service depends on application modules. No imports from API, web or eval | Distinguish capacity, timeout, provider and readiness failures. Test archive refresh, concurrency, leases and shutdown |
| `app/main.py`, `app/api/`, `app/workbench.py` | FastAPI app, auth/limits, schemas, API aliases and assets. Workbench owns bounded history and offline evaluation process lifecycle | API calls service and workbench. Workbench may spawn the documented eval CLI. No ranking or semantic policy | Translate transport/service failures, constrain admin access and reap jobs. Test API mapping, roles, limits, subprocess lock and mount |
| `eval/` | `python -m eval.run_eval`, `python -m eval.compare`, benchmark loading, evidence attribution, human review and reports | Consume application interfaces, isolated stores and injected experiments. Production path has no dependency on evaluation labels or scoring | Detect schema errors and trial failures separately from abstentions. Test legacy reports, grouping, metrics, fake determinism and nonzero exits |
| `scripts/`, `web/`, delivery files | CLI, corpus fetch/publication, local launcher, live Qdrant probe, React API client and pages, install/build commands | Scripts use application or runtime tooling. Web depends on HTTP schema only. No private provider credentials in web assets | Handle startup, API/network errors and offline job failures distinctly. Test entry points, proxy, types, outcomes and asset build |

Dependency direction is UI/CLI/API → service → application stages → domain/config/protocols. Evaluation may call the service and stage interfaces. It supplies experiment adapters outside the request path. Provider implementation stays at composition/runtime edges. Ingestion uses storage plus provider protocols, retrieval returns candidates, context accepts candidates, and generation consumes packed evidence. Tracing observes these flows without deciding outcomes. Validate this direction with import inspection and isolated tests before adding shared modules.

## Pipeline diagrams

### Offline ingestion and publication

```mermaid
flowchart TD
    Pin["Pinned upstream docs and snippets"] --> Corpus["Stage and publish corpus under corpus lock"]
    Corpus --> Lock["Ingestor takes index and corpus locks"]
    Lock --> Parse["Discover, parse, expand snippets"]
    Parse --> Quality["Chunk with provenance and run quality checks"]
    Quality --> Embed["Embed changed chunks and stage vectors with manifest"]
    Embed --> Archive["Validate archive and stage Qdrant collection if configured"]
    Archive --> Publish["Atomic archive publication assigns generation"]
    Publish --> Reader["Service builds vector and BM25 reader pair"]
    Reader --> Request["Requests retain their captured generation"]
    Archive -->|failure before publication| Prior["Prior serving generation stays active"]
    Publish --> Scratch["Candidate release index in isolated location"]
    Scratch --> Audit["M3 target: audit required spans and source inventory"]
    Audit -->|pass| Activate["M6 operator activates verified release"]
    Audit -->|fail| Prior
```

Candidate release audit operates on a scratch publication. Ordinary ingestion retains its atomic transaction. A released Qdrant pointer stays bound to its generation until readers drain.

### Online incumbent

```mermaid
flowchart TD
    Ask["API auth, limits and request lease"] --> Snap["Capture one immutable reader"]
    Snap --> Dense["Query embed and dense search"]
    Snap --> BM["BM25 search"]
    Dense --> Fuse["Equal RRF then final cutoff"]
    BM --> Fuse
    Fuse --> Pack["Generator packs under UTF-8 byte budget"]
    Pack -->|empty| No["no_context"]
    Pack --> Model["Structured generation"]
    Model --> Cite["Validate or run one mode-specific repair"]
    Cite --> Reply["answered, insufficient_context or generation_failed"]
    Ask -->|capacity, timeout or provider exception| Fail["Mapped error response and trace"]
    Model -->|provider failure| Fail
```

### Experimental reranking, context and verification

```mermaid
flowchart TD
    Base["Same immutable reader and fused order"] --> Pool["Bounded shared rerank pool"]
    Pool --> Hybrid["Hybrid control preserves fused order"]
    Pool --> Lexical["Lexical control"]
    Pool --> Neural["Opt-in neural scoring"]
    Neural -->|timeout or invalid batch| Hybrid
    Hybrid --> Rank["Ranked candidate list"]
    Lexical --> Rank
    Neural -->|finite aligned scores| Rank
    Rank --> Context["Pure selection against rendered input budget"]
    Context -->|empty| None["no_context"]
    Context --> Packed["Exact packed excerpts and turn-local aliases"]
    Packed --> Draft["JSON generation and existing citation validation"]
    Draft -->|valid answer| Claims["Experiment extracts atomic claims and checks scope"]
    Packed --> Claims
    Claims --> Map["Resolve each claim to its cited evidence spans"]
    Map --> Judge["Supported, contradicted, insufficient, uncertain or verifier error"]
    Draft -->|invalid or genuine abstention| Existing["Existing outcome and repair rules"]
    Judge -->|shadow| Existing
    Judge -->|only if D24 promoted| Policy["Retain, validate supported partial answer, or abstain"]
    Judge -->|verifier error| Failure["Record execution failure separately"]
```

### Evaluation and observability

```mermaid
flowchart LR
    Fixtures["Frozen labels and pinned run manifest"] --> Compare["Compare controls and candidate on isolated index"]
    Compare --> Stages["Source, index, candidates, rerank pool, packed and cited"]
    Compare --> Gold["Gold-context control"]
    Stages --> Review["Blinded claim, scope and answer review"]
    Gold --> Review
    Review --> Gates["Paired validation and frozen release gates"]
    Runtime["Serving results and errors"] --> Trace["Existing redacted bounded tracer"]
    Trace --> Admin["Protected workbench trace views"]
    Compare --> Metrics["Stage timings, usage, resources and errors"]
    Metrics --> Gates
```
