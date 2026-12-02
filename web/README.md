# Docs Assistant frontend

See [web/AGENTS.md](AGENTS.md) for change and verification rules.

React 19.3, TypeScript, Vite 8, and plain CSS. The four-page reference is
`../design/docs-assistant.html`. Styling tokens are defined in `src/styles.css`;
IBM Plex Sans/Mono are requested from Google Fonts as in the reference. Local
Inter/JetBrains Mono fallbacks and their licenses remain in `public/fonts` for
offline use. The interface uses a dark top navigation, white canvas, blue accents,
and square border-led sections across all four pages.

From the repository root:

```sh
make install-ui       # Node 24.15+ LTS or 26+; install the exact npm lockfile
make run-local        # Ollama, incremental indexing, API, frontend
make test-ui          # TypeScript, interaction/unit tests, formatting
make audit-ui         # audit runtime, build, and test dependencies
make build-ui         # build /app/ assets and copy them into app/web_dist
```

For frontend-only development, `make ui` proxies `/api` to port 8000. Enter keys
in Connection settings, or provide `RAG_API_KEY` and `RAG_LOCAL_UI_ADMIN_KEY` to
the Node process. Never put credentials in variables prefixed `VITE_`.
The automatic local proxy is loopback-only and rejects cross-origin API requests.

Inference providers are configured on the backend: OpenRouter for hosted chat
and embeddings, or Ollama for local inference. The browser's Connection settings
accept RAG query/admin credentials, never an OpenRouter key. Keep
`OPENROUTER_API_KEY` in the backend environment or root `.env`; it is stripped
from the local frontend process environment. Changing providers does not require
rebuilding the frontend. See [the migration guide](../docs/provider-migration.md)
for model selection, index rebuilding, Docker, and evaluation steps.

The Index page identifies the current embedding/chat providers and warns about
possible hosted charges before a full rebuild. Displayed costs remain unknown
(`null` in the API); token counts and request outcomes remain available in Traces.

`src/api.ts` owns HTTP and in-memory credentials; `src/types.ts` defines API
contracts; `src/chat.ts` bounds tab-local conversation storage and history;
`src/components/` holds reusable rendering; `src/pages/` holds the four pages.
`local-proxy.ts` defines the local credential-routing and origin rules.
No HTML from model output is inserted into the DOM. Answers are displayed after
backend validation; the UI does not simulate token streaming.

The production client uses same-origin `/api` routes. FastAPI serves a built app
at `/app/`; the Docker build includes it automatically. No Vite server or Node
runtime is needed in that image. Production credentials are entered in the UI,
kept in memory, and never saved in chat storage or exported chat files.

Run npm commands from `web/`, or use `npm --prefix web <command>` from the
repository root. For example, `npm --prefix web audit` reads the frontend lockfile.
