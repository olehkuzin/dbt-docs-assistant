# Migrate inference providers

See [backend contracts](../app/AGENTS.md) for provider changes and [evaluation rules](../eval/AGENTS.md) for comparisons.

The supported inference providers are OpenRouter and Ollama. Chat and embeddings
can use different providers. The deterministic `hash` embedder and `fake` LLM
remain available for offline tests and evaluation.

## Before switching

Stop API workers and ingestion jobs before changing their configuration. Preserve
the existing corpus and index directories. Do not delete coordination files while
workers are running. Existing vectors cannot be reused with a different embedding
model, provider, or dimension. Use a new index directory when switching embeddings;
changing only the chat model does not require rebuilding embeddings.

Remove the previous provider selectors and unused provider API keys from deployment
configuration, `.env`, CI secrets, and shell exports. Direct Mistral and Cohere
adapters are removed; `MISTRAL_API_KEY` and `COHERE_API_KEY` are no longer used.
Old provider names fail configuration validation rather than falling back silently.
Existing shell variables take precedence over `.env`, so update or unset them too.

## Hosted inference through OpenRouter

Set these values in the backend `.env` or deployment environment:

```dotenv
OPENROUTER_API_KEY=your-openrouter-key
RAG_EMBEDDING_PROVIDER=openrouter
RAG_EMBEDDING_MODEL=openai/text-embedding-3-small
RAG_EMBEDDING_DIM=1536
RAG_INDEX_DIR=data/index_openrouter
RAG_LLM_PROVIDER=openrouter
RAG_LLM_MODEL=openai/gpt-4o-mini
```

Model IDs are configurable OpenRouter slugs (`organization/model`). Chat requests
require JSON output support from the routed provider. Embeddings request the
configured output dimension; choose one supported by the selected model. The
service rejects malformed, non-finite, zero, or incorrectly shaped vectors.

Keep `RAG_API_KEY` and `RAG_ADMIN_API_KEY` as distinct RAG service credentials;
they do not replace `OPENROUTER_API_KEY`. Never put the provider key in browser
Connection settings or a `VITE_` variable.

After reviewing the configuration, build the new index and restart the API:

```sh
make ingest
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Hosted ingestion and queries may incur charges. `/ready` checks that the key is
present without inference; it does not validate the key, model access, or credit.
Provider failures appear in traces and API errors. The old index remains on disk
for rollback; a reader with incompatible settings leaves the shared archive in place. Explicit ingestion can quarantine it by rename.

## Local inference through Ollama

`make run-local` continues to start the local stack, set Ollama provider/model
configuration, and use `data/index_ollama`. It overrides dotenv provider settings
for its child processes and does not edit `.env`.

For a manually managed API, configure:

```dotenv
RAG_EMBEDDING_PROVIDER=ollama
RAG_EMBEDDING_MODEL=qwen3-embedding:0.6b
RAG_EMBEDDING_DIM=1024
RAG_INDEX_DIR=data/index_ollama
RAG_LLM_PROVIDER=ollama
RAG_LLM_MODEL=qwen3.6:latest
RAG_OLLAMA_URL=http://127.0.0.1:11434
```

Start Ollama, pull the two models if missing, then ingest and serve as above.
Use an installed chat model tag from `ollama list`. No hosted API key is required.
For mixed deployments, take the embedding and chat settings independently from
the two examples; `OPENROUTER_API_KEY` is required if either uses OpenRouter.

## Docker

Compose reads the provider settings and OpenRouter key from the environment or
`.env`. It serves the API and compiled frontend; it does not start Ollama.
For a host Ollama server, set `RAG_OLLAMA_URL` to an address reachable from the
container, such as `http://host.docker.internal:11434` on Docker Desktop. A
loopback URL inside the container refers to that container.

Compose fixes its index path to `/app/data/index` in the named volume; the
host-side `RAG_INDEX_DIR` does not change that path. Back up the volume before
migration. Rebuild and recreate the container, then ingest the new embeddings:

```sh
docker compose up --build -d
docker compose exec api python -m scripts.ingest_cli ingest
```

Keep the existing volume for recovery. Do not use `docker compose down -v` as a
migration step. Once ingestion finishes, check `/ready` and the UI's Index page.

## Evaluation and usage

`make eval` and the UI evaluation runner remain offline (`hash`/`fake`). The CLI
supports `--llm openrouter|ollama|fake` and `--embedder openrouter|ollama|hash`,
with `--llm-model`, `--embedding-model`, `--embedding-dim`, and `--ollama-url`
overrides. CLI evaluation pins settings independently of `.env`; provider keys
can still be loaded from it.

`make eval-openrouter` replaces the old hosted evaluation target. It uses
OpenRouter for both embeddings and chat, defaults to the hosted models above,
and uses separate evaluation indexes. Run it only when paid usage is authorized.
Local model evaluation is described in the [README](../README.md#run-both-models-locally-with-ollama).

The static model-price table has been removed. Token counts are still recorded,
but `cost_usd` is `null` and `cost_scope` is `unavailable_use_provider_billing`.
Use the OpenRouter activity dashboard for charges, including embedding calls and
retries. Existing trace/report files remain historical records and are not rewritten.

To roll back an embedding migration, restore the previous supported provider,
model, dimension, index path, and matching configuration together. Restart all
workers so they share the same index generation.
