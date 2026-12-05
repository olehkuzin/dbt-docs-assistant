# dbt documentation RAG service

A Python 3.12 service for retrieving dbt documentation and returning cited answers.
It supports local Ollama models, hosted models through OpenRouter, hybrid retrieval,
incremental ingestion, and a reproducible evaluation harness.

The default `grounded` mode explains and translates the documentation into the
requested language, with validated source references. Citation validation establishes
attribution; it does not prove that each paraphrase is factually supported. Optional
`strict` mode serves only excerpts matching the source text. `basic` mode skips
citation validation and requires explicit API opt-in.

## Repository layout

| Path | Purpose |
| --- | --- |
| `app/` | FastAPI API, service composition, ingestion, retrieval, generation, and providers |
| `web/` | React/TypeScript client, UI tests, and frontend build configuration |
| `tests/` | Offline backend regression tests |
| `eval/` | Evaluation runner, labeled datasets, and small offline smoke corpus |
| `scripts/` | Local launcher, ingestion CLI, corpus publication, and Qdrant checks |
| `docs/` | Development workflow, provider migration, and published evaluation reports |
| `dbt-rag-plan/` | Modernization milestones and acceptance criteria |
| `data/` | Local corpus, indexes, and runtime state (generated, gitignored) |

[ARCHITECTURE.md](ARCHITECTURE.md) explains the design and invariants;
[web/README.md](web/README.md) covers frontend development. Python dependencies
are locked in `uv.lock`; frontend dependencies are locked in `web/package-lock.json`.
`make clean` removes caches and build outputs while preserving local data and indexes.

For development, start with [AGENTS.md](AGENTS.md) from this repository root.
The [development workflow](docs/development.md) covers verification and the
corrected-corpus baseline. Use the [modernization plan](dbt-rag-plan/README.md)
when working on a roadmap milestone.

## Start locally

```bash
make install                         # locked project and development dependencies
cp .env.example .env                 # offline hash/fake defaults
# Fetch an explicitly selected upstream commit; requires network access.
DBT_DOCS_REVISION=<full-40-character-commit> make corpus
make ingest                          # offline with the example settings
make ask
```

The corpus includes `website/docs` and its `website/snippets` dependencies from
[dbt-labs/docs.getdbt.com](https://github.com/dbt-labs/docs.getdbt.com).
Fetching publishes a clean snapshot, removes upstream deletions, records the
commit in `.source.json`, and coordinates with ingestion through a process lock.
The fetcher publishes both directories from the same commit. Ingestion expands static Markdown snippet imports in their parent page and reports missing references in `unresolved_snippets`. Refresh older docs-only snapshots with `make corpus` and re-ingest to restore the missing passages.

The local corpus used for the results below contains 1,208 Markdown/MDX files.

Generate two different credentials, each at least 24 characters, and set
`RAG_API_KEY` and `RAG_ADMIN_API_KEY` in `.env` before serving:

```bash
python3 -c 'import secrets; print(secrets.token_urlsafe(32))'
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Generate each credential separately. The query credential authorizes `/ask`;
the admin credential also authorizes `/ingest` and `/traces`. Missing credentials
fail closed. CLI commands operate directly on the local index and do not require
API credentials.

```bash
curl localhost:8000/ask \
  -H "Authorization: Bearer $RAG_API_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"question":"What is an incremental model?"}'

curl localhost:8000/ingest \
  -H "Authorization: Bearer $RAG_ADMIN_API_KEY" \
  -H 'Content-Type: application/json' -d '{}'
```

The shell variables in these examples must be exported into your shell; the
application's dotenv loader does not export values into its parent shell.

## Run both models locally with Ollama

From this checkout, start the complete local stack with:

```bash
make install-ui  # once: install the React frontend (Node 24.15+ LTS or 26+ required)
make run-local
```

The launcher uses `grounded` answer mode, including when an older `.env` selects
`strict`. Ask, for example, `How do incremental models work? Answer in Russian`.
After updating the code, stop the running stack with Ctrl+C, run `make run-local`
again, and submit a new question. Existing indexes are reused. For verbatim source
excerpts instead, run `.venv/bin/python -m scripts.run_local --answer-mode strict`.

This starts Ollama if needed, downloads missing models, updates the local index,
and serves **Docs Assistant at http://127.0.0.1:8501**. The React/TypeScript
workbench has four pages.

- **Ask:** conversational answers, follow-up questions, language selection,
  Markdown/code, inspectable source passages, retrieval controls, and chat export.
- **Evaluation:** saved metrics, variant comparisons, and an offline evaluation
  runner. The runner uses hash/fake providers and a separate index; it does not
  evaluate Qwen's reasoning or translation and makes no paid provider calls.
- **Traces:** real request outcomes, retrieval stages, timing, tokens, and errors.
  Content remains redacted by default; the current server process supplies recent traces.
- **Index:** current document/chunk counts, provider details, ingestion history,
  incremental updates, and an explicit full-rebuild action.

The first startup builds the embedding index; later starts reuse it. The local
Vite server proxies the API and supplies query/admin credentials in its Node process,
so no keys are embedded in the browser bundle. It listens only on loopback and
rejects cross-origin browser API requests. Connection settings accept keys held
only in browser memory when you run the frontend separately.

Recent conversation turns live in this browser tab's session storage and survive
refreshes. At most ten exchanges are retained; a **New conversation** action clears
them. The API receives up to six recent successful messages within a 6,000-byte
history budget. Previous user questions help retrieve follow-up context; previous
assistant answers are conversation context, never source evidence. Source IDs are
scoped to each answer and resolved against that answer's validated citations.
No key is placed in a browser URL, chat export, or browser storage.

Press Ctrl+C in the terminal to stop the frontend and API together. An Ollama server
started by the launcher is stopped too; an existing Ollama server is left running.
The API remains available at **http://127.0.0.1:8000/docs**. To run just the API use
`.venv/bin/python -m scripts.run_local --api-only`; to attach only the frontend to
an already-running API, use `make ui`.

The launcher uses localhost-only demo API keys unless keys are already exported in
your shell. Existing dotenv provider settings are overridden for the launched local
processes; `.env` and existing indexes are preserved. To select your other
installed chat model, run `.venv/bin/python -m scripts.run_local --chat-model qwen3.8:27b`.

For a built deployment, run `make build-ui`; FastAPI then serves the static app at
**http://127.0.0.1:8000/app/**, with same-origin `/api` routes. Enter API keys using
Connection settings. The Docker build includes this compiled frontend automatically.
Vite is used only for local development. Node is not needed in the runtime image.

The equivalent manual setup is below.

Ollama can serve your installed Qwen chat model and a separate semantic embedding
model. The local setup below uses `qwen3.6:latest` for answers and
[`qwen3-embedding:0.6b`](https://ollama.com/library/qwen3-embedding:0.6b) for
1024-dimensional embeddings. Both run on your machine after the initial model
pull. No OpenRouter key or extra Python dependency is required.

Start Ollama in one terminal (skip this if the Ollama app/server is already running):

```bash
ollama serve
```

In a second terminal, download the embedding model and launch the service:

```bash
# Run from the repository root (GitHub: olehkuzin/dbt-docs-assistant).
ollama pull qwen3-embedding:0.6b

export RAG_EMBEDDING_PROVIDER=ollama
export RAG_EMBEDDING_MODEL=qwen3-embedding:0.6b
export RAG_EMBEDDING_DIM=1024
export RAG_LLM_PROVIDER=ollama
export RAG_LLM_MODEL=qwen3.6:latest
export RAG_OLLAMA_URL=http://127.0.0.1:11434
export RAG_INDEX_DIR=data/index_ollama
# These credentials protect the local RAG HTTP API, not the models.
export RAG_API_KEY=local-query-key-1234567890
export RAG_ADMIN_API_KEY=local-admin-key-1234567890

.venv/bin/python -m scripts.ingest_cli ingest
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Choose a chat-model tag from `ollama list`; `qwen3.8:27b` is another installed option
on this workstation. Chat and embedding models have different jobs and cannot be
substituted for each other. Use the same embedding model for ingestion and queries.
The separate `data/index_ollama` directory preserves existing indexes. After
replacing an Ollama model under the same tag, explicitly re-ingest with `--force`.

Qwen embedding queries use the model's retrieval instruction format; documents
remain unprefixed. Inputs exceeding the embedding model's context fail rather than
being silently truncated. Readiness checks that the configured embedding and chat
models are installed with the required capabilities. Chat requests disable thinking,
request JSON, and reserve input/output context explicitly. The default grounded
mode supports cited explanations and translations; strict mode requires source excerpts.

To measure local retrieval while keeping answer generation deterministic:

```bash
.venv/bin/python -m eval.run_eval --embedder ollama --llm fake \
  --embedding-model qwen3-embedding:0.6b --embedding-dim 1024
# To evaluate your local chat model too, add --llm ollama --llm-model qwen3.6:latest.
```

## API behavior and limits

| Endpoint | Access | Behavior |
|---|---|---|
| `POST /ask` | Query or admin bearer key | Question, optional `top_k` (1–20), `hybrid`, `rerank`, and `prompt_variant` |
| `POST /ingest` | Admin bearer key | Incremental by default; optional `force` and positive `limit` |
| `GET /traces?limit=20` | Admin bearer key | Redacted recent traces and statistics; limit 0–500 |
| `GET /health` | Public | Process liveness; does not contact external providers |
| `GET /ready` | Public | 503 until the index and required credentials/backend are available |

`/ready` checks configuration and the active Qdrant collection when applicable;
it does not make billable model calls or validate OpenRouter account credit.

An omitted `top_k` uses `RAG_DEFAULT_TOP_K`. Answers include `found`, citations,
retrieved ranks, stage latency, usage, and a trace ID. Abstentions always have empty
answer text, including CLI output. Unknown citations, malformed schemas, and
non-finite confidence are rejected. The default `grounded` mode allows synthesis
and translation, requires source references, and normalizes common citation formats.
If there are no inline references, a valid response-wide citation array supplies
the attribution. Mixed inline attribution must cover every paragraph. These checks
do not measure semantic entailment; inspect the cited sources when accuracy matters.

Optional `strict` mode additionally checks each paragraph against source text.
After a validation failure it can select up to two source IDs and construct an
answer from the original passages. Grounded mode instead retries the original
question, preserving its requested language. Genuine model abstentions are never
overridden. Set `RAG_GENERATION_REPAIR_ATTEMPTS=0` to disable the extra call.
The API exposes `answer_status` and `validation_error`, so model-format failures
are distinguishable from insufficient evidence or an empty context. The frontend
shows these separately and lets you inspect retrieved passages even without an answer.
Basic prompts require `RAG_ALLOW_BASIC_API=true` and skip citation validation.

Defaults allow eight concurrent queries and 60 queries per minute per shared
index across worker processes. Excess work returns 429 immediately. Concurrent
ingestion returns 409. Request bodies are limited to 16 KiB; queries have a
90-second deadline and ingestion a 1,800-second deadline. Provider reads check
cooperative deadlines between response chunks and retries. Socket operations have
bounded timeouts; worker capacity remains leased until the operation finishes,
including after HTTP cancellation. Do not remove coordination files while workers
are running.

Context packing uses the UTF-8 byte count as a conservative input budget, including
instructions, the question, headings, and source text. `RAG_MAX_CONTEXT_TOKENS`
defaults to 12,000. Set a budget appropriate to the selected model and reserve its
output-token allowance separately.

## Index publication and migration

`data/index/index.npz` contains vectors, payloads, the document manifest, embedding
identity, ingestion fingerprint, and generation ID. It is written to a unique
temporary file, flushed, fsynced, and published through one atomic rename. A
failed pre-publication write leaves both live retrieval and persisted state intact.
Readers retain one immutable vector/BM25 pair, and workers discover external
commits before their next query.

A process lock serializes writers before reloading the authoritative snapshot.
The index directory and its parent coordination files must reside on a shared
local POSIX filesystem for all workers and CLI processes. Separate machines and
filesystems without reliable `flock`/atomic rename are unsupported. Keep corpus
and index directories separate and non-overlapping.

Change detection includes cleaned content, title, metadata, chunk settings,
embedding configuration, and pipeline version. Missing archives rebuild from
source without relying on stale manifests. Unavailable, unreadable, symlinked,
or completely empty corpus snapshots abort ingestion instead of pruning the index.
An intentional full reset requires a new index directory. Successful deletion of
individual source files is reflected on the next complete ingestion.

Readers leave the archive in place and report incompatibility through readiness.
An explicit ingestion preserves split-file and incompatible/corrupt indexes under
unique sibling `index.stale-*` paths. **The new pipeline requires re-ingestion.**
Do not delete the old index: retain it as a rollback copy. Startup and query paths
do not make paid embedding calls. A quarantine rename failure preserves the
original and reports the filesystem error.

```bash
# After reviewing provider settings, rebuild explicitly:
make ingest
```

For a rollback, run the previous code against its preserved legacy directory.
Changing `RAG_INDEX_DIR` to a new directory is also suitable for parallel migration.

## Parsing and retrieval

The cleaner protects fenced and inline code before removing MDX markup. Chunk
ranges refer exactly to the cleaned document. IDs hash the complete relative path,
including its suffix. Dense embeddings and reranking include the title and heading
hierarchy. BM25 applies document restrictions before selecting candidates, and an
empty allowlist returns no results.

`RAG_CHUNK_MAX_CHARS=1800` is a paragraph/window target. Code blocks stay intact up
to `RAG_CHUNK_HARD_MAX_CHARS=32000`; larger blocks fail ingestion with an actionable
error. Files above `RAG_MAX_DOCUMENT_BYTES=2000000` also fail ingestion. Concise
source chunks are retained with a quality warning instead of silently discarded.

Hybrid retrieval merges vector and BM25 results using reciprocal rank fusion.
The lexical reranker remains opt-in (`RAG_ENABLE_RERANK=false`). It is a deterministic
stand-in for a cross-encoder; measure it on your workload before enabling it.

## Hosted providers and Docker

For an existing deployment, follow the [provider migration guide](docs/provider-migration.md).

OpenRouter requests may incur charges. Configure these values explicitly before ingestion:

```dotenv
OPENROUTER_API_KEY=...
RAG_EMBEDDING_PROVIDER=openrouter
RAG_EMBEDDING_MODEL=openai/text-embedding-3-small
RAG_EMBEDDING_DIM=1536
RAG_INDEX_DIR=data/index_openrouter
RAG_LLM_PROVIDER=openrouter
RAG_LLM_MODEL=openai/gpt-4o-mini
```

Chat and embeddings can independently use `openrouter` or `ollama`. Use an
OpenRouter model slug (`organization/model`) and a chat model supporting JSON
output. Requests use the [OpenRouter chat API](https://openrouter.ai/docs/api/api-reference/chat/create-a-chat-completion)
and [embedding API](https://openrouter.ai/docs/api/api-reference/embeddings/submit-an-embedding-request).
Embedding requests send `dimensions=RAG_EMBEDDING_DIM`; choose a dimension supported
by your model. Returned vector counts, dimensions, and values are validated.

When migrating an existing deployment, replace the old hosted-provider settings
and API key with the values above. Old provider names are no longer accepted.
Use a new index directory and re-ingest: vectors from different embedding models
cannot be reused. Existing index data is preserved on disk; incompatible archives
are quarantined during explicit ingestion. The local launcher still uses Ollama.

Choose a versioned model ID when reproducibility is required. The default alias
may change upstream. `RAG_LLM_MAX_TOKENS=4096` includes reasoning tokens for models
that use them. Provider errors are recorded in traces; HTTP responses expose a
generic error rather than provider payloads. Dotenv parsing uses `python-dotenv`,
with existing environment variables taking precedence.

```bash
docker compose up --build
```

Compose binds to localhost, requires separate API credentials, and defaults to
hash/fake providers. Set provider variables and `OPENROUTER_API_KEY` for hosted models.
The image installs the same locked dependencies as CI and runs as a non-root user.
The named volume mounts `/app/data` so index, locks, quotas, and traces are shared;
the corpus has a nested read-only bind mount. Existing Compose users should back up
the old index volume before changing its mount layout, then rebuild into the new
layout. The container liveness check uses `/health`; traffic readiness uses `/ready`. `/ready` includes a human-readable
`warning` identifying an empty index, a missing model, or an Ollama connection failure.

On the first Docker run, its named volume starts with an empty index even if
`make run-local` previously indexed the docs on the host. Initialize it with:

```bash
docker compose exec api python -m scripts.ingest_cli ingest
```

Wait for ingestion to finish, then open `http://localhost:8000/app/` and enter the
actual `RAG_API_KEY` and `RAG_ADMIN_API_KEY` values from `.env` in Connection settings.
Generated credentials differ from example keys. An HTTP 401 from `/api/workspace`
means browser authorization is missing or invalid; it does not mean the API process
is down. The frontend displays authorization failures separately from readiness.


Qdrant uses the supported [REST query API](https://api.qdrant.tech/api-reference/search/query-points)
over HTTPX; no `qdrant-client` dependency
is required. Configure `RAG_VECTOR_STORE=qdrant`, `RAG_QDRANT_URL`, and optionally
`RAG_QDRANT_API_KEY`. Each commit stages a new collection, waits for acknowledged
uploads and validates the count before publishing the local archive pointer.
Model identity and dimension are validated by the archive; collection names bind
to that identity and generation. All workers still need the shared local index
and coordination directory. Old collections remain available to in-flight readers;
after draining workers, remove retired collections explicitly. Missing or incomplete
active collections are rebuilt on the next ingestion.

## Observability

Traces include successful queries and failures. Question and answer contents are
redacted by default; `RAG_TRACE_CONTENT=true` explicitly enables sensitive content
logging. Files rotate at 5 MB with three backups by default. File logging failure
increments `dropped_logs` and does not fail answer delivery.

`cost_usd` is currently `null` for all providers. Token counts are recorded, but
the service does not infer charges from model names or maintain a price table.
Use OpenRouter's activity dashboard for hosted billing, including embeddings,
retries, and failed calls. Errors are distinct from genuine model abstentions.

## Evaluation and verification

```bash
make test
make lint
make typecheck
.venv/bin/ruff format --check .
make eval
.venv/bin/python -m eval.run_eval --k 5 --min-hit 0.3 --max-errors 0
```

There are 308 offline backend tests and 12 React frontend tests. `make test-ui`
runs the frontend checks.
They cover transaction failures, malformed archives,
process locks, credential boundaries, quota exhaustion, source matching, provenance,
provider contracts, and evaluation failure handling. Wheel imports and `rag-ingest`
are also checked from outside the checkout. CI runs a deterministic smoke evaluation,
a locked-dependency vulnerability scan, wheel installation, Docker build, and an
opt-in live Qdrant integration check. The default pytest suite makes no network calls.

The offline evaluation pins its settings independently of dotenv and environment variables. Reports
record dataset/corpus hashes and settings. `--k` controls actual retrieval and
context depth. Failed calls count as failures, not abstentions; rejected answers
score as empty. Errors are serialized and cause a nonzero exit by default. The
built-in corpus has 19 labeled questions, including five unanswerable questions;
this is too small for statistical performance claims. The smoke fixture exercises
CI plumbing, not production relevance quality.

See the [release record](dbt-rag-plan/07-release.md) for the frozen pipeline and the disposition of the local reranker and verifier trials. The [release workflow](docs/development.md#frozen-release-evaluation) covers the protected comparison and rollback drill.

### Offline results on the local 1208 document corpus

<!-- evaluation-results:start -->
| variant      |   recall@k |      hit@k |        MRR |     nDCG@k |         F1 |     kw cov |   cite acc | answer rate |    abstain |     p95 ms |     cost/q |
|--------------|------------|------------|------------|------------|------------|------------|------------|------------|------------|------------|------------|
| baseline     |      0.286 |      0.357 |      0.274 |      0.250 |      0.084 |      0.218 |      0.214 |      1.000 |      0.000 |        0.3 |        n/a |
| +chunking    |      0.286 |      0.357 |      0.357 |      0.302 |      0.077 |      0.161 |      0.357 |      1.000 |      0.000 |        0.6 |        n/a |
| +hybrid      |      0.464 |      0.500 |      0.363 |      0.385 |      0.129 |      0.325 |      0.286 |      1.000 |      0.000 |       10.2 |        n/a |
| +rerank      |      0.607 |      0.643 |      0.411 |      0.441 |      0.128 |      0.373 |      0.286 |      1.000 |      0.000 |       11.0 |        n/a |
| grounded     |      0.607 |      0.643 |      0.411 |      0.441 |      0.128 |      0.373 |      0.286 |      1.000 |      0.000 |       11.1 |        n/a |
| strict       |      0.607 |      0.643 |      0.411 |      0.441 |      0.128 |      0.373 |      0.286 |      1.000 |      0.000 |       11.9 |        n/a |

The updated extraction and contextual embedding pipeline reaches recall@5 **0.607**
and hit@5 **0.643** with hybrid retrieval plus lexical reranking. Hybrid alone
reaches 0.464 and 0.500. Structure-aware chunking alone does not improve recall on
this small dataset. Reranking improves ranking in this run, but remains opt-in
until validated on a larger representative workload. The earlier audited pipeline
reached recall@5 0.536 at its best. Latency is machine-dependent.

Corpus SHA-256: `18f64daee34aafc68d434d3a6d3df106ff631f5c896883278c30bfcb9eca98ae`.
Dataset SHA-256: `e672c3035dde09487e515ca48bec9d312d77b05514054f7284a4e9b065165583`.
<!-- evaluation-results:end -->

These use hash embeddings and an extractive fake LLM. Generation scores measure
retrieval and extraction, not hosted-model reasoning. The fake LLM answers whenever
context exists, so its unanswerable abstention rate remains zero. Evaluate
real-model abstention and near misses with the local Ollama comparison below.

### Passage-level comparison

The [reviewed eight-question offline report](docs/heldout-offline.md) shows candidate, ranked, packed and cited evidence for each question alongside the final judgment. The full-corpus control used hash embeddings and the extractive stub. The original 19 questions and the smoke set also carry passage labels.

Run the local comparison with Ollama serving the same models as `make run-local`. The default command uses Qwen3.6 chat, Qwen3 embeddings and the grounded prompt. The four arms share an evaluation index and generation policy. A separate gold-context call for every answerable question isolates generator failures. Index creation can take time on a cold machine. See the [baseline runbook](docs/development.md#rerun-the-corrected-corpus-baseline) for a pinned corpus and isolated index.

```bash
.venv/bin/python -m eval.compare
.venv/bin/python -m eval.compare --offline --out eval/reports/comparison-offline.json
.venv/bin/python -m eval.compare --dataset eval/dataset.jsonl --out eval/reports/comparison-original.json
```

The JSON retains the served answers, exact cited text, passage labels, stage IDs, corpus revision when available, and content digests. Review an answered trial against the required facts and cited passages, including alternative valid passages. Add `"review": {"correct": true, "supported": true}` with the appropriate booleans to each answered arm and gold-context control. Use the question's `rubric` or `reference_answer` when grading. Render the judgments with `.venv/bin/python -m eval.compare --render eval/reports/comparison.json`. Unreviewed answerable replies have their own count. Errors receive no abstention credit.
