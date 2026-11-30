import { useEffect, useState } from "react";
import { api } from "../api";
import { errorMessage } from "../chat";
import type { EvaluationReport, Job } from "../types";
import {
  EmptyState,
  ErrorNotice,
  Metric,
  PageHeader,
} from "../components/Common";
import { Icon } from "../components/Icon";

export function EvaluationPage() {
  const [report, setReport] = useState<EvaluationReport | null>(null);
  const [job, setJob] = useState<Job>({ status: "idle", error: null });
  const [loading, setLoading] = useState(true);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState("");
  async function load() {
    setError("");
    try {
      const [data, current] = await Promise.all([
        api.evaluations(),
        api.evaluationStatus(),
      ]);
      setReport(data.report);
      setJob(current);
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
    if (job.status !== "running") return;
    const interval = setInterval(() => {
      void load();
    }, 2000);
    return () => clearInterval(interval);
  }, [job.status]);
  async function run() {
    setStarting(true);
    setError("");
    try {
      setJob(await api.runEvaluation());
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setStarting(false);
    }
  }
  const k = report?.k || 5;
  const best = report?.variants.reduce((a, b) =>
    (b.metrics[`recall@${k}`] || 0) > (a.metrics[`recall@${k}`] || 0) ? b : a,
  );
  const metrics: [string, string][] = [
    [`recall@${k}`, `Recall@${k}`],
    [`hit@${k}`, `Hit@${k}`],
    ["mrr", "MRR"],
    [`ndcg@${k}`, `nDCG@${k}`],
    ["answer_f1", "F1"],
    ["keyword_coverage", "Keyword coverage"],
    ["citation_accuracy", "Citation accuracy"],
    ["answer_rate", "Answer rate"],
    ["abstention_rate_unanswerable", "Abstention"],
    ["p95_latency_ms", "p95 ms"],
    ["errors", "Errors"],
  ];
  return (
    <>
      <PageHeader
        title="Evaluation"
        description="Compare retrieval and answer quality against a labeled question set."
        actions={
          <>
            <button className="secondary" onClick={() => void load()}>
              <Icon name="refresh" size={17} /> Refresh
            </button>
            <button
              className="primary"
              onClick={() => void run()}
              disabled={starting || job.status === "running"}
            >
              {job.status === "running" ? (
                <>
                  <span className="spinner" /> Evaluating…
                </>
              ) : (
                "Run offline evaluation"
              )}
            </button>
          </>
        }
      />
      {error && <ErrorNotice message={error} retry={() => void load()} />}
      {job.error && <ErrorNotice message={job.error} />}
      {job.status === "running" && (
        <p className="notice" role="status">
          Running the hash embedder and extractive test model in a separate
          evaluation index. Your chat index remains available.
        </p>
      )}
      {!report ? (
        <section className="panel">
          <EmptyState
            title={
              loading
                ? "Loading evaluation results…"
                : "No evaluation report yet"
            }
          >
            <p>
              Run an offline evaluation to compare the pipeline variants. This
              uses deterministic local test providers and makes no paid model
              calls.
            </p>
          </EmptyState>
        </section>
      ) : (
        <>
          <div className="metrics-grid">
            <Metric
              label={`Best recall@${k}`}
              value={(best?.metrics[`recall@${k}`] || 0).toFixed(3)}
              detail={best?.variant}
            />
            <Metric
              label={`Best hit@${k}`}
              value={Math.max(
                ...report.variants.map((v) => v.metrics[`hit@${k}`] || 0),
              ).toFixed(3)}
              detail="Gold document among retrieved passages"
            />
            <Metric
              label="Labeled questions"
              value={report.n_questions}
              detail="A regression check, not a statistical benchmark"
            />
            <Metric
              label="Generation provider"
              value={report.settings.llm_provider}
              detail={
                report.settings.llm_provider === "fake"
                  ? "Extractive stub; does not measure Qwen quality"
                  : "Model used for this evaluation"
              }
            />
          </div>
          <div className="evaluation-layout">
            <section className="panel">
              <h2>Retrieval by variant</h2>
              <div className="legend">
                <span>
                  <i />
                  Recall@{k}
                </span>
                <span>
                  <i className="bar-secondary" />
                  MRR
                </span>
              </div>
              <div className="bar-chart">
                {report.variants.map((v) => (
                  <div className="bar-group" key={v.variant}>
                    <strong>{v.variant}</strong>
                    {[
                      [`recall@${k}`, "bar-primary"],
                      ["mrr", "bar-secondary"],
                    ].map(([key, color]) => (
                      <div className="bar-row" key={key}>
                        <div className="bar-track">
                          <div
                            className={color}
                            style={{
                              width: `${Math.max(0, Math.min(1, v.metrics[key] || 0)) * 100}%`,
                            }}
                          />
                        </div>
                        <span>{(v.metrics[key] || 0).toFixed(3)}</span>
                      </div>
                    ))}
                  </div>
                ))}
              </div>
            </section>
            <section className="panel metrics-table">
              <h2>All metrics</h2>
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Variant</th>
                      {metrics.map(([key, label]) => (
                        <th key={key}>{label}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {report.variants.map((v) => (
                      <tr key={v.variant}>
                        <th scope="row" title={v.description}>
                          {v.variant}
                        </th>
                        {metrics.map(([key]) => (
                          <td key={key}>
                            {v.metrics[key] == null
                              ? "—"
                              : v.metrics[key]!.toFixed(
                                  key === "p95_latency_ms"
                                    ? 1
                                    : key === "errors"
                                      ? 0
                                      : 3,
                                )}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="muted">
                Saved run: {report.run_at}. Metrics describe this report’s
                providers and corpus, which may differ from the active chat
                index.
              </p>
            </section>
          </div>
          <section className="panel">
            <h2>How to read these numbers</h2>
            <div className="explanation-grid">
              <div>
                <h3>Retrieval quality</h3>
                <p>
                  Recall and hit rate measure whether expected documents were
                  found. MRR measures how early the first relevant document
                  appears.
                </p>
              </div>
              <div>
                <h3>Answer quality</h3>
                <p>
                  With the fake model, F1 and keyword coverage measure
                  extraction from retrieved text. They do not measure reasoning
                  or translation.
                </p>
              </div>
              <div>
                <h3>Missing evidence</h3>
                <p>
                  Abstention measures refusals on unanswerable questions. A
                  model error counts as a failure, not a correct refusal.
                </p>
              </div>
            </div>
            <details>
              <summary>Report fingerprints</summary>
              <p className="source-path">
                Corpus: {report.corpus_digest}
                <br />
                Dataset: {report.dataset_digest}
              </p>
            </details>
          </section>
        </>
      )}
    </>
  );
}
