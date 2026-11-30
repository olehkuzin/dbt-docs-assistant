import { afterEach, describe, expect, it, vi } from "vitest";
import { api, setCredentials } from "./api";

afterEach(() => {
  vi.unstubAllGlobals();
  setCredentials("", "");
});
describe("API client", () => {
  it("keeps credentials in headers and separates admin actions", async () => {
    const fetch = vi
      .fn()
      .mockResolvedValue({ ok: true, json: async () => ({}) });
    vi.stubGlobal("fetch", fetch);
    setCredentials("query-secret", "admin-secret");
    await api.workspace();
    await api.traces();
    expect(fetch.mock.calls[0][0]).toBe("/api/workspace");
    expect(fetch.mock.calls[0][1].headers.get("Authorization")).toBe(
      "Bearer query-secret",
    );
    expect(fetch.mock.calls[1][1].headers.get("Authorization")).toBe(
      "Bearer admin-secret",
    );
  });
  it("preserves conversation and retrieval options in a request", async () => {
    const fetch = vi
      .fn()
      .mockResolvedValue({ ok: true, json: async () => ({ found: true }) });
    vi.stubGlobal("fetch", fetch);
    const history = [
      { role: "user" as const, content: "Explain incremental models" },
    ];
    await api.ask(
      "And limitations?",
      history,
      { top_k: 8, hybrid: true, rerank: false, prompt_variant: "grounded" },
      new AbortController().signal,
    );
    expect(JSON.parse(fetch.mock.calls[0][1].body)).toMatchObject({
      question: "And limitations?",
      history,
      top_k: 8,
    });
  });
  it("explains unauthenticated requests", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        status: 401,
        json: async () => ({ detail: "invalid credentials" }),
      }),
    );
    await expect(api.workspace()).rejects.toThrow("Connect with an API key");
  });
});
