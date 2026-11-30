import type {
  Answer,
  AskOptions,
  HistoryMessage,
  Workspace,
  Source,
  TraceResponse,
  EvaluationResponse,
  Job,
  IngestRun,
  Readiness,
} from "./types";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}
let queryKey = "";
let adminKey = "";
export function setCredentials(query: string, admin: string) {
  queryKey = query.trim();
  adminKey = admin.trim();
}

async function request<T>(
  path: string,
  options: RequestInit = {},
  admin = false,
): Promise<T> {
  const token = admin ? adminKey || queryKey : queryKey || adminKey;
  const headers = new Headers(options.headers);
  if (options.body) headers.set("Content-Type", "application/json");
  if (token) headers.set("Authorization", `Bearer ${token}`);
  let response: Response;
  try {
    response = await fetch(`/api${path}`, { ...options, headers });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError")
      throw error;
    throw new ApiError(
      0,
      "Cannot reach the API. Start it with make up for Docker, or make run-local.",
    );
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const message =
      response.status === 401
        ? "Connect with an API key to continue."
        : response.status === 429
          ? "The assistant is busy. Please wait a minute and try again."
          : typeof data?.detail === "string"
            ? data.detail
            : `Request failed (${response.status}).`;
    throw new ApiError(response.status, message);
  }
  return data as T;
}
export const api = {
  workspace: () => request<Workspace>("/workspace"),
  ready: async () => {
    const response = await fetch("/api/ready");
    if (response.status !== 200 && response.status !== 503)
      throw new ApiError(response.status, "Readiness check failed.");
    return (await response.json()) as Readiness;
  },
  ask: (
    question: string,
    history: HistoryMessage[],
    options: AskOptions,
    signal: AbortSignal,
  ) =>
    request<Answer>("/ask", {
      method: "POST",
      body: JSON.stringify({ question, history, ...options }),
      signal,
    }),
  source: (id: string) => request<Source>(`/sources/${encodeURIComponent(id)}`),
  traces: () => request<TraceResponse>("/traces?limit=100", {}, true),
  evaluations: () => request<EvaluationResponse>("/evaluations", {}, true),
  evaluationStatus: () => request<Job>("/evaluations/run", {}, true),
  runEvaluation: () =>
    request<Job>("/evaluations/run", { method: "POST" }, true),
  ingest: (force: boolean) =>
    request<IngestRun>(
      "/ingest",
      { method: "POST", body: JSON.stringify({ force }) },
      true,
    ),
};
