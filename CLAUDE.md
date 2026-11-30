# CLAUDE.md

Guidance for Claude Code when working in this repository. Architecture and design
rationale: [ARCHITECTURE.md](ARCHITECTURE.md). Usage and results: [README.md](README.md).

## Commands

```bash
make install                 # uv venv (.venv, Python 3.12) + editable install with dev extras
DBT_DOCS_REVISION=<commit> make corpus  # fetch the dbt docs into data/corpus (needed before the first ingest)
make test-ui                 # React tests, TypeScript and formatting
make build-ui                # compile the frontend for FastAPI /app/
make update-streamlit        # refresh/install the optional UI lock against backend constraints
make test                    # offline pytest suite (~2s): no network, no keys
.venv/bin/pytest             # same suite, but prints the "N passed" summary line
.venv/bin/pytest tests/test_retrieval.py::test_concurrent_reads_during_writes_never_fail  # one test
make lint && make typecheck  # ruff + mypy --strict (app, eval, scripts)
.venv/bin/ruff format --check .   # what CI runs; `make format` applies the fixes
make eval                    # offline eval (hash embedder + fake LLM) -> eval/reports/latest.{json,md}
make ingest                  # incremental ingest with the providers configured in .env
make ask                     # interactive question against data/index
```

CI runs ruff, formatting, mypy, pytest, smoke evaluation, dependency auditing, wheel
installation, Docker build, and an opt-in live Qdrant integration check. Keep all of
them green.

Real-provider commands call Mistral and **cost money**. Only run them when asked:
`make ingest` with `RAG_EMBEDDING_PROVIDER=mistral` re-embeds changed docs (a full
corpus has thousands of chunks), and so do `make eval-mistral` and `make ask`.

## Secrets and local data

- `.env` holds `MISTRAL_API_KEY`. Never print it, commit it, or copy it into the
  Docker build context (`.dockerignore` excludes it).
- `data/` (corpus, index, eval indexes, traces) and generated eval reports are
  gitignored. Don't delete `data/index` casually: rebuilding it with Mistral
  embeddings takes ~14 minutes and costs money.

## Invariants: keep these true

- **Tests stay offline.** Mock HTTP for provider tests (see `tests/test_providers.py`).
  The offline defaults are `hash` / `fake` / lexical.
- **Store and BM25 reads use matching immutable snapshots.** Never mutate the
  published snapshot's arrays or lists in place; build new ones and swap them with a
  single assignment. `test_concurrent_reads_during_writes_never_fail` guards this.
- **Ingestion is all-or-nothing.** Embed everything first, then stage
  `store.replace_docs(...)` and publish vectors and manifest together in one archive.
- **An incompatible index is quarantined, never fatal at load time** (otherwise the
  repairing `ingest` can't run).
- **JSON parsing is literal-first** (`_extract_json_object`). Answers can contain code
  fences, so never strip fences before trying the reply as JSON.
- **Grounded mode supports cited synthesis and translation.** Validate source IDs
  and attribution; this does not establish semantic entailment.
- **Strict mode serves validated source excerpts only:** reject unknown citations,
  uncovered paragraphs and text absent from the cited source.
- **Eval settings don't depend on `.env`** (`eval_settings`). The hash embedder is
  512-dim.

## When you change things

- Changing chunking, retrieval or generation changes the eval. Run `make eval` and
  update the README results table and the text that interprets it. Don't leave
  claims the table contradicts.
- Keep the README test count in sync with `.venv/bin/pytest` output. `make test`
  passes `-q` on top of `addopts = "-q"`, which hides the summary line.
- Mistral API quirks are handled in `MistralLLM`: `top_p=1` with temperature 0,
  chunked message content, and the reasoning-token budget. Keep them when touching
  the client.
