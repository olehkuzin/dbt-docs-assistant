# Backend contracts

Use these rules for backend changes and when updating their tests, callers, or CLI entry points. See [architecture](../ARCHITECTURE.md) for the transaction and request flow.

- Keep serving reads on matching immutable vector and BM25 snapshots. Readers report an incompatible archive through readiness. Explicit ingestion owns quarantine under the writer lock.
- Keep ingestion atomic. Stage vectors and manifest together and publish only after validation. Preserve the active index if a build fails before publication. Keep the embedding identity and corpus/source metadata tied to the index.
- Maintain CLI, API and workbench behavior through their normal entry points. Review [API schemas](api/schemas.py) and [frontend types](../web/src/types.ts) together when changing a response.
- Parse literal JSON before trying wrapper formats. Keep provider errors distinct from evidence-based abstention.
- Grounded generation may synthesize or translate with valid source attribution. Strict mode serves validated source excerpts. A valid citation ID alone does not establish factual support.
- OpenRouter requests use JSON output and `provider.require_parameters=true`. Reject upstream errors and incomplete replies. Use mocked HTTP in provider tests. See [provider migration](../docs/provider-migration.md).
