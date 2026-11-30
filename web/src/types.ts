export type Page = "ask" | "evaluation" | "traces" | "index";
export type AnswerMode = "grounded" | "strict";
export type Outcome =
  "answered" | "insufficient_context" | "generation_failed" | "no_context";
export interface Passage {
  chunk_id: string;
  doc: string;
  section: string;
  score: number;
  rank: number;
}
export interface Citation {
  reference_id: string;
  chunk_id: string;
  doc: string;
  section: string;
  score: number;
  doc_path: string;
}
export interface Answer {
  answer: string;
  found: boolean;
  answer_status: Outcome;
  validation_error: string | null;
  citations: Citation[];
  retrieved: Passage[];
  confidence: number;
  latency_ms: number;
  retrieval_latency_ms: number;
  trace_id: string;
  prompt_variant: string;
  usage: {
    input_tokens: number;
    output_tokens: number;
    cost_usd: number | null;
  };
}
export interface ChatTurn {
  id: string;
  question: string;
  result: Answer;
}
export interface HistoryMessage {
  role: "user" | "assistant";
  content: string;
}
export interface AskOptions {
  top_k: number;
  hybrid: boolean;
  rerank: boolean;
  prompt_variant: AnswerMode;
}
export interface Source {
  chunk_id: string;
  doc: string;
  doc_path: string;
  section: string;
  text: string;
}
export interface IngestRun {
  timestamp: number;
  mode: string;
  docs_seen: number;
  docs_changed: number;
  docs_skipped: number;
  docs_failed: number;
  chunks_written: number;
  vectors_embedded: number;
  latency_ms: number;
}
export interface Workspace {
  chunks: number;
  documents: number;
  embedding_provider: string;
  embedding_model: string;
  embedding_dim: number;
  llm_provider: string;
  llm_model: string;
  vector_store: string;
  hybrid: boolean;
  rerank: boolean;
  prompt_variant: AnswerMode;
  top_k: number;
  generation: string;
  trace_content: boolean;
  runs: IngestRun[];
}
export interface Trace {
  trace_id: string;
  question: string;
  answer: string;
  found: boolean;
  answer_status: Outcome;
  error: string | null;
  prompt_variant: string;
  model: string;
  timestamp: number;
  retrieved: Omit<Passage, "rank">[];
  stage_counts: Record<string, number>;
  latency_ms: number;
  retrieval_latency_ms: number;
  generation_latency_ms: number;
  input_tokens: number;
  output_tokens: number;
  cost_usd: number | null;
}
export interface TraceResponse {
  stats: {
    total: number;
    p50_latency_ms: number;
    p95_latency_ms: number;
    errors: number;
  };
  recent: Trace[];
}
export interface EvaluationReport {
  run_at: string;
  k: number;
  n_questions: number;
  settings: { embedding_provider: string; llm_provider: string };
  corpus_digest: string;
  dataset_digest: string;
  variants: {
    variant: string;
    description: string;
    metrics: Record<string, number | null>;
  }[];
}
export interface EvaluationResponse {
  available: boolean;
  report: EvaluationReport | null;
}
export interface Job {
  status: "idle" | "running" | "completed" | "failed";
  error: string | null;
}

export interface Readiness {
  status: string;
  warning?: string | null;
  chunks?: number;
}
