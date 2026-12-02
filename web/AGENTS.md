# Workbench changes

Use [web/README.md](README.md) for setup, proxy behavior and asset delivery.

- Keep HTTP and credentials in `src/api.ts`, API types in `src/types.ts`, and page logic in `src/pages/`. Reuse components and tokens in `src/components/` and `src/styles.css`.
- Check [backend schemas](../app/api/schemas.py) for response contract changes. Preserve citation links and visible distinctions between insufficient context and execution failures.
- Keep provider keys server-side. Never place secrets in `VITE_*` variables, saved conversations, or exports. Render model output as untrusted content using the existing Markdown renderer.
- Run `make test-ui` from the repository root. Check `make build-ui` when changing routing, assets, or production behavior. For visual changes, exercise the affected page and capture a screenshot for the PR.
