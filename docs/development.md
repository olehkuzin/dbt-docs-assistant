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

## Frozen release evaluation

Use the [candidate freeze](../dbt-rag-plan/07-release.md#candidate-freeze) to verify the code, corpus, model, archive and approved split digests before comparison. Copy the audited `index.npz` and `comparison-embedding.json` into the scratch comparison's `ollama/` directory. Run the preflight controls on development and validation inputs. Open the protected test split once the freeze and preflight are recorded.

```bash
umask 077
PYTHONHASHSEED=0 RAG_ENABLE_HYBRID=true RAG_ENABLE_RERANK=false RAG_VECTOR_STORE=local \
  .venv/bin/python -m eval.compare --corpus "$m6_corpus" --workdir "$m6_workdir" \
  --dataset "$m6_test" --require-reviewed --expected-dataset-sha256 "$m6_test_sha" \
  --reuse-archive-sha256 "$m6_archive_sha" --out "$m6_private/final.json"
.venv/bin/python -m eval.compare --blind-review "$m6_private/final.json" \
  --out "$m6_private/answer-review.json"
```

Set `m6_corpus` and `m6_workdir` to the isolated corpus and comparison directory. Set `m6_test` and `m6_test_sha` from the custodian handoff, `m6_archive_sha` from the ingestion audit, and `m6_private` to a private directory outside the checkout. Retain the raw report on a nonzero exit so execution failures stay in the denominators. Give the reviewer the blinded packet without the separate mapping file. Import the verdicts with `--render --apply-review --review-key --out` and preserve the original report. If a candidate needs tuning after the protected run, use development or validation data for tuning and obtain a fresh protected split for the next release decision.

### Restore a previous release

Before cutover, keep the prior code or image and its configuration, model digests, corpus revision and matching index or Qdrant generation as a set. Drain existing readers. Restart the prior code with `RAG_CORPUS_DIR` and `RAG_INDEX_DIR` pointing to the saved pair, and restore the recorded provider and retrieval settings. Verify `/ready`, the expected index generation and a cited smoke answer. Preserve the prior Qdrant collection until readers have drained. A local rollback rehearsal can switch a scratch index symlink atomically between the candidate and saved archive, with separate service processes for the two code revisions. [Provider restore settings](provider-migration.md) · [M6 rollback strategy](../dbt-rag-plan/07-release.md#rollback-strategy)

## References

[Codex project instructions](https://learn.chatgpt.com/docs/agent-configuration/agents-md) · [Codex best practices](https://learn.chatgpt.com/guides/best-practices)
