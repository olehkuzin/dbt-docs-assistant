import { useState } from "react";
import { api } from "../api";
import { elapsed, errorMessage } from "../chat";
import type { Workspace } from "../types";
import { ErrorNotice, Metric, PageHeader } from "../components/Common";
import { Icon } from "../components/Icon";

const stages = [
  [
    "Parse",
    "Read Markdown and MDX, preserve code, and clean documentation markup.",
  ],
  [
    "Chunk",
    "Split by heading path with overlapping prose windows and protected code fences.",
  ],
  [
    "Quality checks",
    "Filter empty content, boilerplate, and duplicate passages.",
  ],
  [
    "Embed",
    "Generate vectors only for documents that changed since the previous run.",
  ],
  [
    "Publish",
    "Atomically publish vectors, passages, and the manifest as one index generation.",
  ],
];
export function IndexPage({
  workspace,
  refresh,
}: {
  workspace: Workspace | null;
  refresh: () => Promise<void>;
}) {
  const [running, setRunning] = useState(false);
  const [forceDialog, setForceDialog] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  async function ingest(force: boolean) {
    setForceDialog(false);
    setRunning(true);
    setError("");
    setNotice("");
    try {
      const result = await api.ingest(force);
      setNotice(
        `${result.docs_changed} changed documents, ${result.chunks_written} chunks written, ${result.docs_failed} failed. Completed in ${elapsed(result.latency_ms)}.`,
      );
      await refresh();
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setRunning(false);
    }
  }
  const latest = workspace?.runs[0];
  return (
    <>
      <PageHeader
        title="Index"
        description="Keep your documentation up to date. Ingestion is incremental and publishes each update atomically."
        actions={
          <>
            <button
              className="primary"
              disabled={running}
              onClick={() => void ingest(false)}
            >
              {running ? (
                <>
                  <span className="spinner" /> Updating index…
                </>
              ) : (
                <>
                  <Icon name="refresh" size={17} /> Ingest changes
                </>
              )}
            </button>
            <button
              className="secondary"
              disabled={running}
              onClick={() => setForceDialog(true)}
            >
              Force re-index
            </button>
          </>
        }
      />
      {error && <ErrorNotice message={error} />}
      {notice && (
        <p className="notice" role="status">
          {notice}
        </p>
      )}
      {running && (
        <p className="notice" role="status">
          Embedding changed documentation. A first run can take several minutes;
          your last complete index remains available.
        </p>
      )}
      {forceDialog && (
        <section
          className="panel confirm-panel"
          role="alertdialog"
          aria-label="Confirm full re-index"
        >
          <h2>Rebuild every document?</h2>
          <p>
            This recomputes all embeddings and may take several minutes.{" "}
            {workspace?.embedding_provider === "openrouter"
              ? "Your configured hosted embedding provider may charge for this operation."
              : "Your configured embedding model will process the entire corpus."}{" "}
            The current index stays available until the replacement is complete.
          </p>
          <div className="actions">
            <button className="secondary" onClick={() => setForceDialog(false)}>
              Cancel
            </button>
            <button className="primary" onClick={() => void ingest(true)}>
              Rebuild index
            </button>
          </div>
        </section>
      )}
      <div className="metrics-grid">
        <Metric
          label="Documents indexed"
          value={workspace?.documents.toLocaleString() || "—"}
          detail="Records in the current manifest"
        />
        <Metric
          label="Chunks"
          value={workspace?.chunks.toLocaleString() || "—"}
          detail="Searchable documentation passages"
        />
        <Metric
          label="Embedding dimension"
          value={workspace?.embedding_dim || "—"}
          detail={workspace?.embedding_provider}
        />
        <Metric
          label="Last recorded run"
          value={latest ? `${latest.docs_changed} changed` : "No runs recorded"}
          detail={
            latest
              ? new Date(latest.timestamp * 1000).toLocaleString()
              : "Run ingestion to record an update"
          }
        />
      </div>
      <div className="index-layout">
        <section className="panel">
          <h2>Ingestion pipeline</h2>
          <ol className="pipeline">
            {stages.map(([title, text], i) => (
              <li key={title}>
                <span>{i + 1}</span>
                <div>
                  <h3>{title}</h3>
                  <p>{text}</p>
                </div>
              </li>
            ))}
          </ol>
        </section>
        <div className="index-right">
          <section className="panel">
            <h2>Ingestion runs</h2>
            {!workspace?.runs.length ? (
              <p className="muted">
                No ingestion history has been recorded yet. Existing indexed
                documents are still searchable.
              </p>
            ) : (
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Time</th>
                      <th>Mode</th>
                      <th>Changed documents</th>
                      <th>Vectors embedded</th>
                      <th>Failures</th>
                      <th>Duration</th>
                    </tr>
                  </thead>
                  <tbody>
                    {workspace.runs.map((run) => (
                      <tr key={run.timestamp}>
                        <td>
                          {new Date(run.timestamp * 1000).toLocaleString()}
                        </td>
                        <td>{run.mode}</td>
                        <td>{run.docs_changed}</td>
                        <td>{run.vectors_embedded}</td>
                        <td>{run.docs_failed}</td>
                        <td>{elapsed(run.latency_ms)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
          <section className="panel">
            <h2>Providers</h2>
            <dl className="provider-list">
              <div>
                <dt>Embedding model</dt>
                <dd>{workspace?.embedding_model || "—"}</dd>
              </div>
              <div>
                <dt>Chat model</dt>
                <dd>{workspace?.llm_model || "—"}</dd>
              </div>
              <div>
                <dt>Vector store</dt>
                <dd>{workspace?.vector_store || "—"}</dd>
              </div>
              <div>
                <dt>Hybrid search</dt>
                <dd>{workspace?.hybrid ? "Enabled" : "Disabled"}</dd>
              </div>
              <div>
                <dt>Reranking default</dt>
                <dd>{workspace?.rerank ? "Enabled (lexical)" : "Disabled"}</dd>
              </div>
              <div>
                <dt>Index format</dt>
                <dd>Atomic index.npz archive</dd>
              </div>
            </dl>
            <p className="notice">
              Changing the embedding model or dimension requires re-indexing.
              Compatible indexes are reused on restart.
            </p>
          </section>
        </div>
      </div>
    </>
  );
}
