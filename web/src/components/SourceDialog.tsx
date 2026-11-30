import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import type { Source } from "../types";
import { errorMessage } from "../chat";
import { Icon } from "./Icon";
import { ErrorNotice } from "./Common";
import { Markdown } from "./Markdown";

export function SourceDialog({
  id,
  onClose,
}: {
  id: string;
  onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [source, setSource] = useState<Source | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    dialog.current?.showModal();
  }, []);
  useEffect(() => {
    let active = true;
    setSource(null);
    setError("");
    api
      .source(id)
      .then((value) => {
        if (active) setSource(value);
      })
      .catch((e) => {
        if (active) setError(errorMessage(e));
      });
    return () => {
      active = false;
    };
  }, [id]);
  return (
    <dialog
      ref={dialog}
      className="source-dialog"
      aria-labelledby="source-title"
      onClose={onClose}
      onClick={(e) => {
        if (e.target === dialog.current) onClose();
      }}
    >
      <div className="dialog-content">
        <header>
          <div>
            <span className="muted">Source passage</span>
            <h2 id="source-title">{source?.doc || "Reading source…"}</h2>
          </div>
          <button
            className="icon-button"
            aria-label="Close source"
            onClick={onClose}
          >
            <Icon name="close" />
          </button>
        </header>
        {error ? (
          <ErrorNotice message={error} />
        ) : source ? (
          <>
            <p className="source-path">
              {source.doc_path} {source.section && ` / ${source.section}`}
            </p>
            <Markdown text={source.text} />
            <footer>
              Original indexed text · <code>{source.chunk_id}</code>
            </footer>
          </>
        ) : (
          <p role="status">Loading the original passage…</p>
        )}
      </div>
    </dialog>
  );
}
