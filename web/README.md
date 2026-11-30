# Docs Assistant frontend

React 19.3, TypeScript, Vite 8, and plain CSS. The four-page reference is
`../design/Docs Assistant (1).html`. Styling tokens are defined in `src/styles.css`;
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
