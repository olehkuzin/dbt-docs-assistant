import { useEffect, useState } from "react";
import { api } from "../api";
import { cost, elapsed, errorMessage } from "../chat";
import type { TraceResponse } from "../types";
import {
  EmptyState,
  ErrorNotice,
  Metric,
  OutcomeBadge,
  PageHeader,
} from "../components/Common";
import { Icon } from "../components/Icon";

export function TracesPage({
  selectedId,
  onSource,
}: {
  selectedId: string;
  onSource: (id: string) => void;
}) {
  const [data, setData] = useState<TraceResponse | null>(null);
  const [selected, setSelected] = useState(selectedId);
  const [filter, setFilter] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  async function load() {
    setError("");
    try {
      setData(await api.traces());
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setLoading(false);
    }
  }
  useEffect(() => {
    void load();
  }, []);
  useEffect(() => {
    if (selectedId) setSelected(selectedId);
  }, [selectedId]);
  const recent =
    data?.recent.filter((t) =>
      `${t.trace_id} ${t.question} ${t.answer_status}`
        .toLowerCase()
        .includes(filter.toLowerCase()),
    ) || [];
  const trace = data?.recent.find((t) => t.trace_id === selected) || recent[0];
  return (
    <>
      <PageHeader
        title="Traces"
        description="Inspect the evidence, timing, and outcome of each assistant request."
        actions={
          <button className="secondary" onClick={() => void load()}>
            <Icon name="refresh" size={17} /> Refresh
          </button>
        }
      />
      {error && <ErrorNotice message={error} retry={() => void load()} />}
      {data && (
        <div className="metrics-grid">
          <Metric label="Recorded requests" value={data.stats.total} />
          <Metric
            label="Median latency"
            value={elapsed(data.stats.p50_latency_ms)}
          />
          <Metric
            label="p95 latency"
            value={elapsed(data.stats.p95_latency_ms)}
          />
          <Metric label="Errors" value={data.stats.errors} />
        </div>
      )}
      <p className="notice">
        Question and answer text is redacted unless content tracing is enabled
        by the operator. Recent requests are held in the current server process.
      </p>
      {!data?.recent.length ? (
        <section className="panel">
          <EmptyState
            title={
              loading ? "Loading request traces…" : "No request traces yet"
            }
          >
            <p>
              Ask the assistant a question, then return here to inspect the
              request.
            </p>
          </EmptyState>
        </section>
      ) : (
        <div className="traces-layout">
          <section className="panel trace-list">
            <h2>Recent requests</h2>
            <label className="search-input">
              <Icon name="search" size={16} />
              <input
                aria-label="Filter traces"
                placeholder="Filter by ID or outcome"
                value={filter}
                onChange={(e) => setFilter(e.target.value)}
              />
            </label>
            {recent.map((t) => (
              <button
                className={`trace-item ${trace?.trace_id === t.trace_id ? "selected" : ""}`}
                key={t.trace_id}
                onClick={() => setSelected(t.trace_id)}
              >
                <div>
                  <code>{t.trace_id.slice(0, 8)}</code>
                  <span>{elapsed(t.latency_ms)}</span>
                </div>
                <OutcomeBadge
                  status={
                    t.answer_status ||
                    (t.found ? "answered" : "insufficient_context")
                  }
                />
                <p>
                  {t.question === "[redacted]"
                    ? "Question content is redacted"
                    : t.question}
                </p>
                <small>{new Date(t.timestamp * 1000).toLocaleString()}</small>
              </button>
            ))}
            {!recent.length && <p>No traces match this filter.</p>}
          </section>
          {trace && (
            <section className="panel trace-detail">
              <header>
                <div>
                  <h2>Request {trace.trace_id.slice(0, 8)}</h2>
                  <p className="muted">
                    {trace.model} · {trace.prompt_variant}
                  </p>
                </div>
                <OutcomeBadge
                  status={
                    trace.answer_status ||
                    (trace.found ? "answered" : "insufficient_context")
                  }
                />
              </header>
              {trace.error && (
                <ErrorNotice message={`Request error: ${trace.error}`} />
              )}
              <h3>Latency</h3>
              <div className="timing-bars">
                {[
                  ["Retrieval", trace.retrieval_latency_ms],
                  ["Generation", trace.generation_latency_ms],
                ].map(([name, duration]) => (
                  <div className="timing-row" key={name}>
                    <span>{name}</span>
                    <div className="bar-track">
                      <div
                        className="bar-primary"
                        style={{
                          width: `${Math.min(100, (Number(duration) / (trace.latency_ms || 1)) * 100)}%`,
                        }}
                      />
                    </div>
                    <code>{elapsed(Number(duration))}</code>
                  </div>
                ))}
              </div>
              <h3>Retrieval stages</h3>
              <div className="stage-list">
                {Object.entries(trace.stage_counts).map(([stage, count]) => (
                  <span key={stage}>
                    {stage.replaceAll("_", " ")} <strong>{count}</strong>
                  </span>
                ))}
              </div>
              <h3>Retrieved passages</h3>
              {trace.retrieved.map((p, i) => (
                <button
                  className="trace-passage"
                  key={p.chunk_id}
                  onClick={() => onSource(p.chunk_id)}
                >
                  <span className="rank">#{i + 1}</span>
                  <span>
                    <strong>{p.doc}</strong>
                    <small>{p.section}</small>
                  </span>
                  <code>{p.score.toFixed(4)}</code>
                </button>
              ))}
              {!trace.retrieved.length && (
                <p className="muted">
                  No passages were recorded for this request.
                </p>
              )}
              <div className="metrics-grid compact">
                <Metric
                  label="Total latency"
                  value={elapsed(trace.latency_ms)}
                />
                <Metric
                  label="Input tokens"
                  value={trace.input_tokens.toLocaleString()}
                />
                <Metric
                  label="Output tokens"
                  value={trace.output_tokens.toLocaleString()}
                />
                <Metric label="Cost estimate" value={cost(trace.cost_usd)} />
              </div>
            </section>
          )}
        </div>
      )}
    </>
  );
}
