import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { api } from "../api";
import {
  cost,
  downloadText,
  elapsed,
  errorMessage,
  historyFor,
  loadConversation,
  saveConversation,
} from "../chat";
import type { AskOptions, ChatTurn, Workspace } from "../types";
import {
  EmptyState,
  ErrorNotice,
  OutcomeBadge,
  PageHeader,
} from "../components/Common";
import { Icon } from "../components/Icon";
import { Markdown } from "../components/Markdown";

const examples = [
  "How do incremental models work?",
  "How do I test my dbt models?",
  "Explain snapshots and when to use them.",
];
export function AskPage({
  workspace,
  resetKey,
  onSource,
  onTrace,
}: {
  workspace: Workspace | null;
  resetKey: number;
  onSource: (id: string) => void;
  onTrace: (id: string) => void;
}) {
  const [turns, setTurns] = useState<ChatTurn[]>(loadConversation);
  const [question, setQuestion] = useState("");
  const [pending, setPending] = useState("");
  const [error, setError] = useState("");
  const [language, setLanguage] = useState("auto");
  const [options, setOptions] = useState<AskOptions>({
    top_k: workspace?.top_k || 5,
    hybrid: workspace?.hybrid ?? true,
    rerank: workspace?.rerank ?? false,
    prompt_variant:
      workspace?.prompt_variant === "strict" ? "strict" : "grounded",
  });
  const controller = useRef<AbortController | null>(null);
  const end = useRef<HTMLDivElement>(null);
  const firstReset = useRef(resetKey);
  const initialized = useRef(false);
  useEffect(() => {
    if (workspace && !initialized.current) {
      initialized.current = true;
      setOptions({
        top_k: workspace.top_k,
        hybrid: workspace.hybrid,
        rerank: workspace.rerank,
        prompt_variant:
          workspace?.prompt_variant === "strict" ? "strict" : "grounded",
      });
    }
  }, [workspace]);
  useEffect(() => {
    saveConversation(turns);
  }, [turns]);
  useEffect(() => {
    if (firstReset.current !== resetKey) {
      firstReset.current = resetKey;
      controller.current?.abort();
      setTurns([]);
      setError("");
      setQuestion("");
      setPending("");
      document.getElementById("question")?.focus();
    }
  }, [resetKey]);
  useEffect(() => () => controller.current?.abort(), []);
  useEffect(() => {
    if (turns.length || pending)
      end.current?.scrollIntoView({ behavior: "instant", block: "nearest" });
  }, [turns.length, pending]);

  async function ask(event: FormEvent) {
    event.preventDefault();
    const text = question.trim();
    if (!text || pending) return;
    const abort = new AbortController();
    controller.current = abort;
    setError("");
    setPending(text);
    setQuestion("");
    const languages: Record<string, string> = {
      ru: "Russian",
      en: "English",
      uk: "Ukrainian",
      de: "German",
    };
    const prompt =
      language === "auto"
        ? text
        : `${text}\n\nAnswer in ${languages[language]}.`;
    try {
      const result = await api.ask(
        prompt,
        historyFor(turns),
        options,
        abort.signal,
      );
      if (!abort.signal.aborted)
        setTurns((previous) =>
          [
            ...previous,
            { id: crypto.randomUUID(), question: text, result },
          ].slice(-10),
        );
    } catch (e) {
      if (!abort.signal.aborted) {
        setError(errorMessage(e));
        setQuestion(text);
      }
    } finally {
      if (controller.current === abort) {
        setPending("");
        controller.current = null;
      }
    }
  }
  const latest = turns.at(-1)?.result;
  return (
    <>
      <PageHeader
        title="Ask the dbt docs"
        description="A conversation with your documentation. Every answer comes with sources."
        actions={
          turns.length > 0 && (
            <button
              className="secondary"
              onClick={() =>
                downloadText(
                  "dbt-conversation.md",
                  turns
                    .map(
                      (t) =>
                        `## ${t.question}\n\n${t.result.answer || t.result.answer_status}\n\n${t.result.citations.map((c) => `- ${c.doc}: ${c.doc_path} / ${c.section}`).join("\n")}`,
                    )
                    .join("\n\n---\n\n"),
                )
              }
            >
              <Icon name="download" size={17} /> Export chat
            </button>
          )
        }
      />
      <form className="panel composer" onSubmit={ask}>
        <label htmlFor="question">
          {turns.length ? "Ask a follow-up" : "Your question"}
        </label>
        <div className="composer-input">
          <textarea
            id="question"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            maxLength={1900}
            rows={3}
            placeholder={
              turns.length
                ? "What else would you like to know?"
                : "How do incremental models work?"
            }
            onKeyDown={(e) => {
              if (
                e.key === "Enter" &&
                !e.shiftKey &&
                !e.nativeEvent.isComposing
              ) {
                e.preventDefault();
                e.currentTarget.form?.requestSubmit();
              }
            }}
          />
          {pending ? (
            <button
              type="button"
              className="secondary"
              onClick={() => {
                controller.current?.abort();
                setPending("");
                setQuestion(pending);
              }}
            >
              <Icon name="close" size={16} /> Stop waiting
            </button>
          ) : (
            <button
              className="primary send-button"
              disabled={!question.trim() || workspace?.chunks === 0}
            >
              Run query
            </button>
          )}
        </div>
        {!turns.length && (
          <div className="suggestions">
            <span>Examples</span>
            {examples.slice(0, 2).map((q) => (
              <button type="button" key={q} onClick={() => setQuestion(q)}>
                {q}
              </button>
            ))}
          </div>
        )}
        <div className="composer-tools">
          <label>
            Language
            <select
              value={language}
              onChange={(e) => setLanguage(e.target.value)}
              disabled={!!pending}
            >
              <option value="auto">Match my question</option>
              <option value="en">English</option>
              <option value="ru">Русский</option>
              <option value="uk">Українська</option>
              <option value="de">Deutsch</option>
            </select>
          </label>
          <span className="composer-hint">
            Enter to send · Shift+Enter for a new line
          </span>
        </div>
        <details className="retrieval-options" open>
          <summary>
            <Icon name="settings" size={16} /> Answer settings
          </summary>
          <div className="options-grid">
            <label>
              Passages
              <select
                value={options.top_k}
                onChange={(e) =>
                  setOptions({ ...options, top_k: Number(e.target.value) })
                }
                disabled={!!pending}
              >
                {[3, 5, 8, 12].map((k) => (
                  <option value={k} key={k}>
                    {k}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Answer style
              <select
                value={options.prompt_variant}
                onChange={(e) =>
                  setOptions({
                    ...options,
                    prompt_variant: e.target
                      .value as AskOptions["prompt_variant"],
                  })
                }
                disabled={!!pending}
              >
                <option value="grounded">Explain and translate</option>
                <option value="strict">Verbatim source excerpts</option>
              </select>
            </label>
            <label className="checkbox">
              <input
                type="checkbox"
                checked={options.hybrid}
                onChange={(e) =>
                  setOptions({ ...options, hybrid: e.target.checked })
                }
                disabled={!!pending}
              />{" "}
              Hybrid search
            </label>
            <label className="checkbox">
              <input
                type="checkbox"
                checked={options.rerank}
                onChange={(e) =>
                  setOptions({ ...options, rerank: e.target.checked })
                }
                disabled={!!pending}
              />{" "}
              Rerank passages
            </label>
          </div>
          <p className="muted">
            Verbatim mode preserves the source language. Explanation mode
            supports translation.
          </p>
        </details>
      </form>
      <div className="chat-layout">
        <div className="chat-main">
          {!turns.length && !pending && (
            <EmptyState title="Ask a question to begin">
              <p>
                The assistant will search your documentation and show a cited
                answer here.
              </p>
            </EmptyState>
          )}
          <section
            className="conversation"
            aria-label="Conversation"
            aria-live="polite"
            aria-busy={!!pending}
          >
            {turns.map((turn, index) => (
              <article className="chat-turn" key={turn.id}>
                <div className="user-message">
                  <span className="avatar">You</span>
                  <p>{turn.question}</p>
                </div>
                <div className="panel assistant-message">
                  <header>
                    <div className="assistant-name">
                      <Icon name="book" size={18} />
                      <strong>Docs Assistant</strong>
                    </div>
                    <OutcomeBadge status={turn.result.answer_status} />
                  </header>
                  {turn.result.found ? (
                    <Markdown
                      text={turn.result.answer}
                      onCitation={(n) => {
                        const citation = turn.result.citations.find(
                          (c) => c.reference_id === `c${n}`,
                        );
                        if (citation) onSource(citation.chunk_id);
                      }}
                    />
                  ) : (
                    <div className="abstention">
                      <h3>
                        {turn.result.answer_status === "generation_failed"
                          ? "The model response could not be validated."
                          : "I need more evidence to answer that."}
                      </h3>
                      <p>
                        {turn.result.answer_status === "generation_failed"
                          ? "Try the question again. You can still inspect the retrieved passages."
                          : "Try adding the dbt feature, command, or configuration you mean. The retrieved passages are available to inspect."}
                      </p>
                    </div>
                  )}
                  {turn.result.citations.length > 0 && (
                    <div className="citations">
                      <h3>Citations</h3>
                      {turn.result.citations.map((citation) => (
                        <button
                          key={citation.chunk_id}
                          className="citation-card"
                          onClick={() => onSource(citation.chunk_id)}
                        >
                          <span className="citation-number">
                            {citation.reference_id.replace(/^c/, "")}
                          </span>
                          <span>
                            <strong>{citation.doc}</strong>
                            <small>
                              {citation.section || citation.doc_path}
                            </small>
                          </span>
                          <span className="citation-score">
                            {citation.score.toFixed(4)}
                          </span>
                          <span className="text-link">Read passage</span>
                        </button>
                      ))}
                    </div>
                  )}
                  <footer className="answer-footer">
                    <span>{elapsed(turn.result.latency_ms)}</span>
                    <span>
                      {turn.result.usage.input_tokens.toLocaleString()} in /{" "}
                      {turn.result.usage.output_tokens.toLocaleString()} out
                    </span>
                    <button
                      className="text-button"
                      onClick={() => onTrace(turn.result.trace_id)}
                    >
                      View trace
                    </button>
                    {index === turns.length - 1 && (
                      <span className="muted">
                        {turn.result.prompt_variant === "strict"
                          ? "Verbatim excerpts"
                          : "Cited explanation"}
                      </span>
                    )}
                  </footer>
                </div>
              </article>
            ))}
            {pending && (
              <article className="chat-turn">
                <div className="user-message">
                  <span className="avatar">You</span>
                  <p>{pending}</p>
                </div>
                <div className="panel thinking" role="status">
                  <span className="spinner" />
                  <div>
                    <strong>Reading your documentation</strong>
                    <p>
                      Finding relevant passages and checking source references…
                    </p>
                  </div>
                </div>
              </article>
            )}
            <div ref={end} />
          </section>
          {error && <ErrorNotice message={error} />}
          {turns.length > 0 && !pending && (
            <button
              className="text-button followup-link"
              onClick={() => document.getElementById("question")?.focus()}
            >
              Ask another question
            </button>
          )}
          <p className="chat-disclaimer">
            Check the sources when accuracy matters. Recent turns are kept in
            this browser tab; the assistant receives a bounded conversation
            history.
          </p>
        </div>
        <aside className="retrieved-panel">
          <div className="panel">
            <h2>Retrieved passages</h2>
            <p className="muted">
              {latest
                ? `${latest.retrieved.length} passages for your latest question`
                : "Evidence will appear here after you ask a question."}
            </p>
            {latest?.retrieved.map((passage) => (
              <button
                key={passage.chunk_id}
                className="retrieved-item"
                onClick={() => onSource(passage.chunk_id)}
              >
                <div>
                  <span className="rank">#{passage.rank}</span>
                  <span className="score">{passage.score.toFixed(4)}</span>
                </div>
                <strong>{passage.doc}</strong>
                <small>{passage.section || "Overview"}</small>
                <span className="score-track" aria-hidden="true">
                  <span
                    style={{
                      width: `${(Math.max(0, passage.score) / Math.max(...(latest?.retrieved.map((p) => Math.max(0, p.score)) || [1]), 0.0001)) * 100}%`,
                    }}
                  />
                </span>
              </button>
            ))}
            {latest && (
              <div className="retrieval-summary">
                <span>
                  Retrieval{" "}
                  <strong>{elapsed(latest.retrieval_latency_ms)}</strong>
                </span>
                <span>
                  Total <strong>{elapsed(latest.latency_ms)}</strong>
                </span>
                <span>
                  Cost estimate <strong>{cost(latest.usage.cost_usd)}</strong>
                </span>
              </div>
            )}
          </div>
          <div className="source-note">
            <Icon name="book" size={18} />
            <p>
              Sources are the original indexed passages. Open any passage to
              inspect the evidence behind an answer.
            </p>
          </div>
        </aside>
      </div>
    </>
  );
}
