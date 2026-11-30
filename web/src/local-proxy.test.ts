import { describe, expect, it } from "vitest";
import { isAdminPath, isAllowedLocalRequest } from "../local-proxy";

describe("local credential proxy", () => {
  it("recognizes admin routes before and after the Vite path rewrite", () => {
    for (const path of [
      "/api/traces?limit=20",
      "/traces?limit=20",
      "/ingest",
      "/evaluations/run",
      "/api/evaluations",
    ])
      expect(isAdminPath(path)).toBe(true);
    for (const path of [
      "/ask",
      "/api/ask",
      "/workspace",
      "/sources/test",
      "/ingestion",
    ])
      expect(isAdminPath(path)).toBe(false);
  });
  it("blocks foreign origins and cross-site browser requests", () => {
    expect(
      isAllowedLocalRequest("https://attacker.example", "cross-site"),
    ).toBe(false);
    expect(isAllowedLocalRequest(undefined, "cross-site")).toBe(false);
    expect(isAllowedLocalRequest("http://127.0.0.1:8501", "same-origin")).toBe(
      true,
    );
    expect(isAllowedLocalRequest("http://localhost:8501", "same-origin")).toBe(
      true,
    );
  });
});
