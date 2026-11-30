import { useCallback, useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { api, ApiError, setCredentials } from "./api";
import { errorMessage } from "./chat";
import type { Page, Workspace } from "./types";
import { Icon } from "./components/Icon";
import { ErrorNotice } from "./components/Common";
import { SourceDialog } from "./components/SourceDialog";
import { AskPage } from "./pages/AskPage";
import { EvaluationPage } from "./pages/EvaluationPage";
import { TracesPage } from "./pages/TracesPage";
import { IndexPage } from "./pages/IndexPage";

const navigation: { page: Page; title: string }[] = [
  { page: "ask", title: "Ask" },
  { page: "evaluation", title: "Evaluation" },
  { page: "traces", title: "Traces" },
  { page: "index", title: "Index" },
];
function currentPage(): Page {
  const hash = location.hash.slice(1).split("?")[0];
  return navigation.some((n) => n.page === hash) ? (hash as Page) : "ask";
}
function ConnectionDialog({
  onClose,
  onSave,
}: {
  onClose: () => void;
  onSave: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const [query, setQuery] = useState("");
  const [admin, setAdmin] = useState("");
  useEffect(() => {
    ref.current?.showModal();
  }, []);
  function save(event: FormEvent) {
    event.preventDefault();
    setCredentials(query, admin);
    onSave();
    onClose();
  }
  return (
    <dialog
      ref={ref}
      onClose={onClose}
      className="connection-dialog"
      aria-labelledby="connection-title"
    >
      <form className="dialog-content" onSubmit={save}>
        <header>
          <h2 id="connection-title">Connect to your service</h2>
          <button
            type="button"
            className="icon-button"
            aria-label="Close connection settings"
            onClick={onClose}
          >
            <Icon name="close" />
          </button>
        </header>
        <p>
          The local launcher connects automatically. For a separately hosted
          API, enter your keys here. They stay in memory until this page closes
          or reloads.
        </p>
        <label>
          Query API key
          <input
            type="password"
            autoComplete="off"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </label>
        <label>
          Admin API key{" "}
          <span className="muted">(for traces, evaluation, and indexing)</span>
          <input
            type="password"
            autoComplete="off"
            value={admin}
            onChange={(e) => setAdmin(e.target.value)}
          />
        </label>
        <button className="primary">Connect</button>
      </form>
    </dialog>
  );
}
export default function App() {
  const [page, setPage] = useState<Page>(currentPage);
  const [workspace, setWorkspace] = useState<Workspace | null>(null);
  const [ready, setReady] = useState(false);
  const [needsAuth, setNeedsAuth] = useState(false);
  const [readinessWarning, setReadinessWarning] = useState("");
  const [error, setError] = useState("");
  const [sourceId, setSourceId] = useState("");
  const [traceId, setTraceId] = useState("");
  const [connection, setConnection] = useState(false);
  const [resetKey, setResetKey] = useState(0);
  const [revision, setRevision] = useState(0);
  const refresh = useCallback(async () => {
    // Readiness is public; authentication failure must not hide the server diagnosis.
    const [metadata, status] = await Promise.allSettled([
      api.workspace(),
      api.ready(),
    ]);
    if (metadata.status === "fulfilled") {
      setWorkspace(metadata.value);
      setNeedsAuth(false);
      setError("");
    } else {
      const unauthenticated =
        metadata.reason instanceof ApiError && metadata.reason.status === 401;
      setNeedsAuth(unauthenticated);
      setError(
        unauthenticated
          ? "Connection required: enter the query and admin keys from your .env in Connection settings."
          : errorMessage(metadata.reason),
      );
      if (unauthenticated) setWorkspace(null);
    }
    if (status.status === "fulfilled") {
      setReady(status.value.status === "ready");
      setReadinessWarning(status.value.warning || "");
    } else {
      setReady(false);
      setReadinessWarning(
        "The API readiness check could not be completed. Check that the service is running.",
      );
    }
  }, []);

  useEffect(() => {
    void refresh();
    const timer = setInterval(() => void refresh(), 30000);
    return () => clearInterval(timer);
  }, [refresh]);
  useEffect(() => {
    const change = () => setPage(currentPage());
    window.addEventListener("hashchange", change);
    return () => window.removeEventListener("hashchange", change);
  }, []);
  useEffect(() => {
    document.title = `${navigation.find((n) => n.page === page)?.title} · Docs Assistant`;
  }, [page]);
  function navigate(next: Page) {
    location.hash = next;
    setPage(next);
  }
  return (
    <div className="app-shell">
      <a
        href="#main"
        className="skip-link"
        onClick={(event) => {
          event.preventDefault();
          document.getElementById("main")?.focus();
        }}
      >
        Skip to content
      </a>
      <header className="topbar">
        <a className="brand" href="#ask" aria-label="Docs Assistant home">
          DOCS<span>/</span>ASSISTANT
        </a>
        <nav aria-label="Primary">
          {navigation.map((item) => (
            <a
              key={item.page}
              href={`#${item.page}`}
              aria-current={page === item.page ? "page" : undefined}
              className={page === item.page ? "active" : ""}
            >
              {item.title}
            </a>
          ))}
        </nav>
        <div className="header-status" role="status">
          <span className={`status-dot ${ready ? "ready" : ""}`} />
          {workspace && (
            <span className="status-detail">
              {workspace.chunks.toLocaleString()} chunks ·{" "}
              {workspace.embedding_provider}/{workspace.embedding_dim} ·{" "}
            </span>
          )}
          <strong>
            {needsAuth
              ? "API key required"
              : ready
                ? "Index ready"
                : workspace?.chunks
                  ? "Model unavailable"
                  : "Service not ready"}
          </strong>
        </div>
        <div className="header-actions">
          <button
            className="header-action"
            title="New conversation"
            aria-label="New conversation"
            onClick={() => {
              setResetKey((key) => key + 1);
              navigate("ask");
            }}
          >
            <Icon name="plus" size={18} />
          </button>
          <button
            className="header-action"
            title="Connection settings"
            aria-label="Connection settings"
            onClick={() => setConnection(true)}
          >
            <Icon name="settings" size={18} />
          </button>
        </div>
      </header>
      <main id="main" className="main-content" tabIndex={-1}>
        {error && (
          <div className="connection-error">
            <ErrorNotice message={error} retry={() => void refresh()} />
            <button className="text-button" onClick={() => setConnection(true)}>
              Connection settings
            </button>
          </div>
        )}
        {!ready && (readinessWarning || workspace) && (
          <p className="notice warning">
            {readinessWarning ||
              (workspace?.chunks
                ? "The index is loaded, but a model is not ready. Check that Ollama and both configured models are available."
                : "The index is empty. Open Index and ingest your documentation to start chatting.")}
          </p>
        )}
        {/* Keep the chat mounted so navigation never discards an in-flight answer. */}
        <div hidden={page !== "ask"}>
          <AskPage
            workspace={workspace}
            resetKey={resetKey}
            onSource={setSourceId}
            onTrace={(id) => {
              setTraceId(id);
              navigate("traces");
            }}
          />
        </div>
        {page === "evaluation" && (
          <EvaluationPage key={`evaluation-${revision}`} />
        )}
        {page === "traces" && (
          <TracesPage
            key={`traces-${revision}`}
            selectedId={traceId}
            onSource={setSourceId}
          />
        )}
        {page === "index" && (
          <IndexPage workspace={workspace} refresh={refresh} />
        )}
      </main>
      {sourceId && (
        <SourceDialog id={sourceId} onClose={() => setSourceId("")} />
      )}
      {connection && (
        <ConnectionDialog
          onClose={() => setConnection(false)}
          onSave={() => {
            setRevision((r) => r + 1);
            void refresh();
          }}
        />
      )}
    </div>
  );
}
