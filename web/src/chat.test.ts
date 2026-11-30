import { describe, expect, it } from "vitest";
import { historyFor } from "./chat";
import type { Answer, ChatTurn } from "./types";

const answer: Answer = {
  answer: "An explanation [c1]",
  found: true,
  answer_status: "answered",
  validation_error: null,
  citations: [],
  retrieved: [],
  confidence: 0.8,
  latency_ms: 10,
  retrieval_latency_ms: 2,
  usage: { input_tokens: 10, output_tokens: 20, cost_usd: null },
  trace_id: "test",
  prompt_variant: "grounded",
};
const turn = (question: string, text: string): ChatTurn => ({
  id: question,
  question,
  result: { ...answer, answer: text },
});
describe("bounded conversation history", () => {
  it("sends successful recent turns without old source references", () => {
    const history = historyFor([
      turn("Explain incremental models", "Обрабатывают новые строки. [c1]"),
      { ...turn("missing", ""), result: { ...answer, found: false } },
    ]);
    expect(history).toEqual([
      { role: "user", content: "Explain incremental models" },
      { role: "assistant", content: "Обрабатывают новые строки. " },
    ]);
  });
  it("bounds UTF-8 bytes and never starts with an orphan assistant message", () => {
    const history = historyFor(
      Array.from({ length: 10 }, (_, i) =>
        turn(`${i}😀`.repeat(500), "я".repeat(1900)),
      ),
    );
    expect(
      history.reduce(
        (n, m) => n + new TextEncoder().encode(m.content).length,
        0,
      ),
    ).toBeLessThanOrEqual(6000);
    expect(history.length).toBeLessThanOrEqual(6);
    expect(history[0]?.role).not.toBe("assistant");
  });
});
