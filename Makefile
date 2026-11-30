.PHONY: install corpus lint format typecheck test eval eval-mistral up down ingest ask clean run-local install-ui ui build-ui test-ui audit-ui streamlit update-streamlit

install:
	uv sync --locked --extra dev --python 3.12
	$(MAKE) install-ui

corpus:
	./scripts/fetch_corpus.sh

lint:
	.venv/bin/ruff check .

format:
	.venv/bin/ruff format .

typecheck:
	.venv/bin/mypy app eval scripts

test:
	.venv/bin/pytest -q

eval:
	.venv/bin/python -m eval.run_eval

# real-provider evaluation (needs MISTRAL_API_KEY); rebuilds the index because
# mistral-embed is 1024-dim vs the offline hash embedder's 512
eval-mistral:
	.venv/bin/python -m eval.run_eval --llm mistral --embedder mistral

ingest:
	.venv/bin/python -m scripts.ingest_cli ingest

ask:
	@read -p "question: " q; .venv/bin/python -m scripts.ingest_cli ask "$$q"

up:
	docker compose up --build

down:
	docker compose down

clean:
	rm -rf data/index data/eval_index .pytest_cache .ruff_cache .mypy_cache

# Starts Ollama if needed, pulls missing models, indexes docs and serves /docs.
run-local:
	.venv/bin/python -m scripts.run_local

# React frontend; Node 24.15+ LTS or Node 26+ and npm are required.
install-ui:
	cd web && npm ci --ignore-scripts

ui:
	cd web && npm run dev

build-ui:
	cd web && RAG_WEB_BASE=/app/ npm run build
	.venv/bin/python -c 'import shutil; shutil.copytree("web/dist", "app/web_dist", dirs_exist_ok=True)'

test-ui:
	cd web && npm run typecheck && npm test && npm run format:check

# Full audit, including the frontend test and build toolchain.
audit-ui:
	cd web && npm run audit

# Previous lightweight UI remains available as an optional fallback.
streamlit:
	.venv/bin/python -m streamlit run app/frontend/streamlit_app.py --server.address 127.0.0.1 --server.port 8501

# Refresh the optional UI lock without changing the backend's locked dependencies.
update-streamlit:
	uv export --locked --no-dev --no-hashes --no-emit-project --output-file .venv/streamlit-backend-constraints.txt
	uv pip compile requirements-ui.in --constraint .venv/streamlit-backend-constraints.txt --universal --python-version 3.12 --output-file requirements-ui.txt
	uv pip install --python .venv -r requirements-ui.txt
