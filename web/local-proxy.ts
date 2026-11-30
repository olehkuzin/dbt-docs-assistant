/** Vite rewrites /api before forwarding, so accept both path forms. */
export function isAdminPath(path: string) {
  return /^\/(?:api\/)?(?:traces|ingest|evaluations)(?:\/|\?|$)/.test(path);
}
export function isAllowedLocalRequest(
  origin: string | undefined,
  site: string | string[] | undefined,
) {
  return (
    site !== "cross-site" &&
    (!origin ||
      ["http://127.0.0.1:8501", "http://localhost:8501"].includes(origin))
  );
}
