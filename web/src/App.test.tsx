// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import App from "./App";
import { Markdown, safeHref } from "./components/Markdown";
import { setCredentials } from "./api";

const workspace = {
  chunks: 120,
  documents: 20,
  embedding_provider: "ollama",
  embedding_model: "qwen3-embedding:0.6b",
  embedding_dim: 1024,
  llm_provider: "ollama",
  llm_model: "qwen3.6:latest",
  vector_store: "local",
  hybrid: true,
  rerank: false,
  prompt_variant: "grounded",
  top_k: 5,
  generation: "g1",
  trace_content: false,
  runs: [],
};
const response = {
  answer: "Инкрементальные модели обрабатывают новые строки. [c1]",
  found: true,
  answer_status: "answered",
  validation_error: null,
  citations: [
    {
      reference_id: "c1",
      chunk_id: "source-1",
      doc: "Incremental models",
      section: "Overview",
      doc_path: "models.md",
      score: 0.9,
    },
  ],
  retrieved: [
    {
      chunk_id: "source-1",
      doc: "Incremental models",
      section: "Overview",
      score: 0.9,
      rank: 1,
    },
  ],
  confidence: 0.8,
  latency_ms: 1200,
  retrieval_latency_ms: 10,
  trace_id: "trace-1",
  prompt_variant: "grounded",
  usage: { input_tokens: 100, output_tokens: 50, cost_usd: null },
};
beforeEach(() => {
  sessionStorage.clear();
  location.hash = "#ask";
  setCredentials("", "");
  Element.prototype.scrollIntoView = vi.fn();
  HTMLDialogElement.prototype.showModal = function () {
    this.setAttribute("open", "");
  };
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, init?: RequestInit) => {
      const payload =
        path === "/api/workspace"
          ? workspace
          : path === "/api/ready"
            ? { status: "ready" }
            : path === "/api/ask"
              ? response
              : path.startsWith("/api/sources/")
                ? {
                    chunk_id: "source-1",
                    doc: "Original passage",
                    doc_path: "models.md",
                    section: "Overview",
                    text: "Incremental models only transform new rows.",
                  }
                : path === "/api/traces?limit=100"
                  ? {
                      stats: {
                        total: 0,
                        p50_latency_ms: 0,
                        p95_latency_ms: 0,
                        errors: 0,
                      },
                      recent: [],
                    }
                  : path === "/api/evaluations/run"
                    ? {
                        status: init?.method === "POST" ? "running" : "idle",
                        error: null,
                      }
                    : path === "/api/ingest"
                      ? {
                          docs_changed: 3,
                          chunks_written: 10,
                          docs_failed: 0,
                          latency_ms: 1200,
                        }
                      : { available: false, report: null };
      return { ok: true, status: 200, json: async () => payload };
    }),
  );
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});
describe("four-page documentation assistant", () => {
  it("submits a Russian question, opens the real source, and sends a follow-up with history", async () => {
    render(<App />);
    await screen.findByText("Index ready");
    fireEvent.change(screen.getByLabelText("Your question"), {
      target: { value: "How do incremental models work? Answer in russian" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Run query" }));
    await screen.findByText(/Инкрементальные модели обрабатывают/);
    fireEvent.click(screen.getByRole("button", { name: "Read citation 1" }));
    await screen.findByText("Original passage");
    expect(
      screen.getByText("Incremental models only transform new rows."),
    ).toBeTruthy();
    fireEvent.click(screen.getByLabelText("Close source"));
    fireEvent.change(screen.getByLabelText("Ask a follow-up"), {
      target: { value: "What are their limitations?" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Run query" }));
    await waitFor(() =>
      expect(
        vi.mocked(fetch).mock.calls.filter((c) => c[0] === "/api/ask"),
      ).toHaveLength(2),
    );
    const calls = vi
      .mocked(fetch)
      .mock.calls.filter((c) => c[0] === "/api/ask");
    expect(
      JSON.parse(calls[1][1]?.body as string).history[0].content,
    ).toContain("incremental models");
  });
  it("navigates all four pages and shows honest empty states", async () => {
    render(<App />);
    await screen.findByText("Index ready");
    fireEvent.click(screen.getByRole("link", { name: "Evaluation" }));
    await screen.findByText("No evaluation report yet");
    expect(
      screen.getByRole("button", { name: "Run offline evaluation" }),
    ).toBeTruthy();
    fireEvent.click(screen.getByRole("link", { name: "Traces" }));
    await screen.findByText("No request traces yet");
    fireEvent.click(screen.getByRole("link", { name: "Index" }));
    await screen.findByText("Ingestion pipeline");
    expect(screen.getByRole("button", { name: "Ingest changes" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Force re-index" }));
    expect(
      screen.getByRole("alertdialog", { name: "Confirm full re-index" }),
    ).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(
      vi.mocked(fetch).mock.calls.some((c) => c[0] === "/api/ingest"),
    ).toBe(false);
  });
  it("keeps model markup inert and blocks dangerous URLs", () => {
    render(
      <Markdown
        text={
          '<img src=x onerror="alert(1)">\n\n[click](javascript:alert%281%29)\n\n```sql\nselect 1;\n```'
        }
      />,
    );
    expect(document.querySelector("img")).toBeNull();
    expect(document.querySelector("a")).toBeNull();
    expect(screen.getByText("select 1;")).toBeTruthy();
    expect(safeHref("https://docs.getdbt.com/docs")).toContain("https://");
    expect(safeHref("data:text/html,evil")).toBeUndefined();
  });
});

it("starts an offline evaluation and runs incremental ingestion from the UI", async () => {
  render(<App />);
  await screen.findByText("Index ready");
  fireEvent.click(screen.getByRole("link", { name: "Evaluation" }));
  await screen.findByText("No evaluation report yet");
  fireEvent.click(
    screen.getByRole("button", { name: "Run offline evaluation" }),
  );
  await waitFor(() =>
    expect(
      vi
        .mocked(fetch)
        .mock.calls.some(
          ([path, init]) =>
            path === "/api/evaluations/run" && init?.method === "POST",
        ),
    ).toBe(true),
  );
  await screen.findByText(/Running the hash embedder/);
  fireEvent.click(screen.getByRole("link", { name: "Index" }));
  fireEvent.click(
    await screen.findByRole("button", { name: "Ingest changes" }),
  );
  await waitFor(() =>
    expect(
      vi
        .mocked(fetch)
        .mock.calls.some(
          ([path, init]) =>
            path === "/api/ingest" &&
            JSON.parse(init?.body as string).force === false,
        ),
    ).toBe(true),
  );
});

it("distinguishes missing browser credentials from an empty Docker index", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string) => ({
      ok: false,
      status: path === "/api/ready" ? 503 : 401,
      json: async () =>
        path === "/api/ready"
          ? {
              status: "not_ready",
              chunks: 0,
              warning:
                "The documentation index is empty. Open Index and choose Ingest changes.",
            }
          : { detail: "invalid credentials" },
    })),
  );
  render(<App />);
  await screen.findByText("API key required");
  expect(screen.getByText(/The documentation index is empty/)).toBeTruthy();
  expect(
    screen.getByText(/enter the query and admin keys from your .env/),
  ).toBeTruthy();
});
