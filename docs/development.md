# Development workflow

Start with [AGENTS.md](../AGENTS.md) at the repository root. It maps tasks to the relevant guidance. The [README](../README.md) covers setup and operating the service. [ARCHITECTURE.md](../ARCHITECTURE.md) describes the runtime. The [modernization plan](../dbt-rag-plan/README.md) records work still to be evaluated.

## Scope the change

For a focused request, define the expected behavior and find its normal entry point and nearest test. For a multi-step change, record the goal, relevant files, constraints, acceptance checks, and rollback in the relevant plan module or PR description. When resuming, read the last recorded result and check the branch and artifacts before repeating work. Repository instructions should reflect a recurring convention or a failure the team wants to prevent.

## Choose the right check

Run commands from this repository's root. A fresh backend environment can use `uv sync --locked --extra dev --python 3.12` without installing the frontend. `make install` sets up both.

- For Python changes, run the focused pytest targets first. Use `make lint`, `make typecheck`, and `.venv/bin/ruff format --check .` for broader checks. Run the backend suite for cross-module behavior.
- For UI changes, use `make test-ui` and exercise the changed interaction. Use `make build-ui` when the production mount or bundle is affected.
- For RAG changes, first run the deterministic smoke evaluation with an isolated index. Use the full offline benchmark and a controlled local model run when the change affects the behavior those benchmarks measure.

```bash
rag_check_dir="$(mktemp -d)"
.venv/bin/python -m eval.run_eval \
  --corpus eval/smoke_corpus \
  --dataset eval/smoke_dataset.jsonl \
  --min-hit 0.5 \
  --workdir "$rag_check_dir/index" \
  --out "$rag_check_dir/report"
```

Record what passed, what failed, and what you could not verify. A smoke run checks the pipeline and fixtures. Model quality claims require live inference and reviewed answers.

## Rerun the corrected-corpus baseline

Use the [M0 acceptance criteria](../dbt-rag-plan/01-baseline.md) and keep the existing index. In the following block, replace the revision placeholder with a full dbt docs commit SHA. Choose a commit whose docs and snippets match the benchmark labels. Use an isolated corpus and comparison index in one scratch directory.

```bash
rag_baseline_dir="$(mktemp -d)"
dbt_docs_revision='<full dbt docs commit SHA>'
./scripts/fetch_corpus.sh "$rag_baseline_dir/corpus" "$dbt_docs_revision"
```

Check the published `.source.json` and snippet directory, then confirm that Ollama can reach both models with `ollama list`. Record the resolved model digests, Ollama version, hardware, and whether each timing run was cold or warm. Comparison uses the same generation policy across retrieval arms. Record any environment overrides that affect retrieval or context.

```bash
.venv/bin/python -m eval.compare \
  --corpus "$rag_baseline_dir/corpus" \
  --dataset eval/heldout.jsonl \
  --workdir "$rag_baseline_dir/comparison" \
  --out "$rag_baseline_dir/comparison.json"
```

Read the JSON evidence stages and cited passages. For the predicate question, check that the SQL syntax rule was parsed, indexed, retrieved, packed and cited by the serving arm. Review answered trials against the rubric and accept alternative citations when they support the answer. Save the original JSON, add the review fields to a copy, and render it with `.venv/bin/python -m eval.compare --render path/to/reviewed.json`.

A completion note should include the code commit, corpus and model identities, commands, supported answers and abstentions by arm, representative failures, latency, and unresolved gates. Update the plan with the result. For a provider or index migration, keep the previous config and index available for rollback.

## References

[Codex project instructions](https://learn.chatgpt.com/docs/agent-configuration/agents-md) · [Codex best practices](https://learn.chatgpt.com/guides/best-practices)
