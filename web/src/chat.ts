import type { ChatTurn, HistoryMessage } from "./types";

const STORAGE_KEY = "docs-assistant:conversation:v1";
export function loadConversation(): ChatTurn[] {
  try {
    const value: unknown = JSON.parse(
      sessionStorage.getItem(STORAGE_KEY) || "[]",
    );
    if (!Array.isArray(value)) return [];
    return value
      .filter(
        (turn): turn is ChatTurn =>
          typeof turn?.id === "string" &&
          typeof turn?.question === "string" &&
          typeof turn?.result?.answer === "string" &&
          Array.isArray(turn.result.citations) &&
          Array.isArray(turn.result.retrieved) &&
          turn.result.usage != null,
      )
      .slice(-10);
  } catch {
    return [];
  }
}
export function saveConversation(turns: ChatTurn[]) {
  try {
    sessionStorage.setItem(STORAGE_KEY, JSON.stringify(turns.slice(-10)));
  } catch {
    /* Chat works without storage. */
  }
}
export function historyFor(turns: ChatTurn[]): HistoryMessage[] {
  const recent: HistoryMessage[] = turns
    .filter((t) => t.result.found)
    .slice(-3)
    .flatMap((t) => [
      { role: "user" as const, content: t.question.slice(0, 2000) },
      {
        role: "assistant" as const,
        content: t.result.answer.replace(/\[c\d+\]/gi, "").slice(0, 2000),
      },
    ]);
  const encoder = new TextEncoder();
  let bytes = 0;
  const result: HistoryMessage[] = [];
  for (const message of [...recent].reverse()) {
    const size = encoder.encode(message.content).length;
    if (bytes + size > 6000) break;
    bytes += size;
    result.unshift(message);
  }
  // Never start with an assistant answer whose user question was excluded.
  if (result[0]?.role === "assistant") result.shift();
  return result;
}
export function downloadText(name: string, text: string) {
  const url = URL.createObjectURL(
    new Blob([text], { type: "text/markdown;charset=utf-8" }),
  );
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  URL.revokeObjectURL(url);
}
export function elapsed(ms: number) {
  return ms >= 1000 ? `${(ms / 1000).toFixed(1)} s` : `${Math.round(ms)} ms`;
}
export function cost(value: number | null | undefined) {
  return value == null ? "Not priced" : `$${value.toFixed(5)}`;
}
export function errorMessage(error: unknown) {
  return error instanceof Error
    ? error.message
    : "Something went wrong. Try again.";
}
