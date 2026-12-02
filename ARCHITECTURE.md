# Architecture

See [backend contracts](app/AGENTS.md) for changes to this design.

The composition root in `app/service.py` wires ingestion, retrieval, generation,
observability, and provider protocols. [README.md](README.md) describes operation,
configuration, migration, and measured results.

## Transaction boundary

Ingestion acquires nonblocking index and corpus process locks, reloads the latest
published archive, and stages changes on a private store snapshot. It parses and
embeds every changed document before writing anything visible. The staged manifest
and vectors are serialized into one `index.npz` archive. Fsync and atomic rename
publish the complete generation; only then does the service adopt its state.
A directory-fsync failure after publication is logged as a durability warning,
rather than falsely reporting rollback of an already-published commit.

The manifest records zero-chunk documents independently of vectors. The ingestion
fingerprint includes embedding identity, dimension, chunk configuration and pipeline
version; document hashes include cleaned body, title and metadata. Limited runs
cannot mark a complete migration as finished. Missing archives reset incremental
state. Failed discovery, unreadable documents, symlinks and entirely empty corpora
cannot authorize deletion.

Only ingestion under the writer lock quarantines legacy split files and invalid archives by unique rename, never
recursive deletion. Quarantine failure preserves the original. Migration changes
chunk IDs and embedding representations, so legacy indexes require explicit
re-ingestion. No model calls occur during startup or index recovery.

## Consistent readers and worker coordination

`LocalVectorStore` stores row-aligned vectors and payloads in an immutable snapshot.
A request refreshes the archive version under a short local refresh lock, then owns
a retriever with a matching vector snapshot and BM25 index. Retrieval and generation
run outside that refresh lock, so slow providers do not serialize queries. Old
requests finish against their own generation while new requests see a committed
replacement. Direct store mutation is reserved for staging and standalone tests.

POSIX file locks coordinate ingestion, corpus publication, query leases and quotas
across processes sharing the index parent directory. Coordination files must not
be deleted while workers are running. This is a single-machine design; independent
hosts or unreliable network-filesystem locking require a different coordinator.

The Qdrant adapter subclasses the local snapshot store. An immutable remote
collection is uploaded and count-checked before its generation is published in the
local archive. The REST `/points/query` endpoint reads the exact collection bound
to the request's generation. An upload failure leaves the active pointer unchanged.
Previous collections remain available until operators drain readers and remove
retired collections. API credentials and the HTTP connection are reused across
snapshots, then closed during application shutdown.

## Parsing and retrieval

Markdown cleaning protects inline and fenced code. Fence delimiters retain their
actual length and closing syntax. Section/window extraction preserves exact source
slices and offsets. Small content is retained; oversized prose is windowed and code
blocks have a separate hard limit. Input documents also have a maximum size.
Document IDs hash complete relative paths to prevent lossy slug collisions.

Dense indexing and lexical reranking include title and heading context. Vector and
BM25 candidate retrieval both apply document restrictions before ranking; `None`
means unrestricted and an empty list means no documents. Reciprocal rank fusion
merges the signals. The lexical reranker is configurable and disabled by default.

## Generation and source guarantees

All prompt variants request the same JSON schema. The response model validates
boolean/string/array types and finite numeric confidence. Parsing remains literal
JSON first, whole-response fences second, prose-wrapped JSON last.

Grounded mode is the default: it permits faithful explanations and translations
in the requested language, with known source references and paragraph attribution.
Reference validation does not prove semantic support. A response-wide citation
array is accepted when there are no inline citations; otherwise every paragraph
must include references. Validation failures get one bounded retry of the same
question. Genuine abstentions are not retried.

Strict answers must cite every paragraph inline, list exactly those known IDs,
and contain verbatim source excerpts after whitespace normalization and removal
of citation markers. A valid reference alone cannot authorize invented prose.
Rejected answers are cleared for every caller, including CLI and evaluation.
This guarantees traceable excerpts, not source truth or question relevance.
Basic mode permits synthesis and is an explicit API opt-in.

Context is packed under a conservative UTF-8-byte input budget including the
question, system instructions, headers and full heading paths. Oversized chunks
are omitted from the prompt rather than cut inside SQL; no selected context
produces an immediate abstention. OpenRouter requests use JSON mode and require
parameter support from the routed
provider. Typed text extraction excludes reasoning; malformed or failed responses,
truncation, and empty replies are provider failures. Bounded response reads,
transient-error retries and cooperative operation deadlines cover hosted calls.

## API and observability

Query and admin bearer credentials are distinct. Missing credentials fail closed.
Administrative endpoints require the admin key. Basic prompts cannot bypass the
citation validation policy unless the operator explicitly enables them. Body size, body
read time, query concurrency, request quota and operation duration are bounded.
HTTP cancellation does not release a worker's capacity lease prematurely.

Liveness is independent of backend readiness. Readiness checks index availability,
required credentials, and Qdrant collection count without billable model calls.
Blocking checks execute in worker threads.

Successful and failed requests produce traces. Content is redacted by default,
file retention is bounded and process-coordinated, and telemetry persistence errors
do not fail successful answers. Token usage is recorded; costs remain unknown
(`null`) for all providers. No
static price table is applied to routed models.

## Evaluation and delivery

Evaluation pins every setting independently of environment and dotenv. The cutoff
is copied into the actual retrieval configuration. Only served text is scored;
errors cannot earn abstention credit. Reports retain per-question errors, dataset
and corpus fingerprints, settings, latency, availability and nullable cost fields.
Threshold violations and provider failures return nonzero status.

The wheel includes the CLI and evaluation modules. Local installation, CI and
Docker use `uv.lock`. CI also checks an installed wheel, deterministic offline
quality thresholds, dependency advisories and a live Qdrant contract. Default tests
remain offline. The live integration script explicitly creates and removes unique
remote test collections.

## Hosted model providers

`OpenRouterEmbedder` and `OpenRouterLLM` call OpenRouter's embeddings and chat
completion REST endpoints using server-side `OPENROUTER_API_KEY`. Embeddings are
batched, returned in input order, checked for shape and finite nonzero values,
and normalized before staging. The requested output dimension is explicit.
Readiness checks for the key without making an inference request. Switching
embedding providers changes the index identity and requires re-ingestion.
Operational steps are in [docs/provider-migration.md](docs/provider-migration.md).

## Local model providers

`OllamaEmbedder` and `OllamaLLM` share the existing bounded HTTP transport, with
proxy environment variables disabled for the local endpoint. Embedding batches
are small, inputs are never silently truncated, and vector shape, finiteness and
normalization are checked. Qwen3 embedding queries include the upstream retrieval
instruction; document inputs retain their original contextual representation.

Chat uses Ollama's non-streaming JSON API, disables thinking, and sets both the
output allowance and combined context budget. Incomplete/truncated replies are
provider failures. Readiness inspects installed model capabilities without doing
inference. Ollama costs are reported as unknown local compute, never using a
hosted model price just because a model tag happens to match a pricing alias.

## React documentation workbench

`web/` contains a React 19, TypeScript, and Vite application with four pages matching
`design/docs-assistant.html`. Components, typed API access, conversation utilities,
and pages live in separate modules. The refreshed design uses IBM Plex typography
through Google Fonts with licensed local font fallbacks, a dark top navigation,
and border-led sections. Markdown is rendered as React elements; raw HTML and
images remain inert, and external links accept HTTP(S) only.

The local launcher starts the API on port 8000 and Vite on loopback port 8501. Vite
proxies `/api` and injects query or admin authorization from server environment
variables, rejecting cross-origin browser requests. Credentials never enter the
compiled client. Running Node directly lets the launcher stop the actual dev server
without leaving npm child processes behind. Docker and `make build-ui` compile the
client for `/app/`; FastAPI serves those static files and same-origin `/api` aliases.
That deployment accepts credentials into browser memory through Connection settings.
The original authenticated API endpoints remain available.

The browser retains up to ten conversation exchanges in tab session storage. The
API accepts bounded user/assistant history; it rejects system roles, more than eight
messages, or over 6,000 UTF-8 bytes. Only earlier user questions anchor follow-up
retrieval. Prior assistant answers are explicitly untrusted context, not factual
evidence. Context packing counts conversation bytes. Citation IDs are turn-local;
responses include the exact source alias so inline citations remain correct when
context packing skips an oversized passage.

Workspace metadata comes from the current immutable store snapshot. Ingestion
history is a bounded atomic JSON sidecar and cannot roll back successful index
publication if recording fails. Administrative routes expose aggregate evaluation
reports without per-question content and launch a separate hash/fake subprocess.
Evaluation jobs use a process lock and separate index directory, account for running,
completed and failed states, and stop at application shutdown. Recent traces remain
process-local and content-redacted unless explicitly configured otherwise.

## Citation recovery and answer outcomes

Recent local traces showed that citation-array mismatches and missing inline
markers were being presented as insufficient evidence. Citation normalization now
uses valid inline references as the authoritative list, accepts grouped/bracketed
markers, and attaches missing markers only to text verified against an explicitly
cited source. Unknown IDs and unsupported prose remain rejected.

One optional recovery call selects at most two source IDs after a validation
failure. The server projects their actual stored text into the answer; rejected
model prose is never served. Honest `found=false` responses are not retried. Usage
counts both calls. API, tracing and UI distinguish `answered`, `insufficient_context`,
`generation_failed` and `no_context`; retrieved sources remain inspectable in the UI.
