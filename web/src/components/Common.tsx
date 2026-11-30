import type { ReactNode } from "react";
import type { Outcome } from "../types";
import { Icon } from "./Icon";

export function PageHeader({
  title,
  description,
  actions,
}: {
  title: string;
  description: string;
  actions?: ReactNode;
}) {
  return (
    <header className="page-header">
      <div>
        <h1>{title}</h1>
        <p>{description}</p>
      </div>
      {actions && <div className="actions">{actions}</div>}
    </header>
  );
}
export function EmptyState({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  return (
    <div className="empty-state">
      <span className="empty-icon">
        <Icon name="book" size={28} />
      </span>
      <h2>{title}</h2>
      <div>{children}</div>
    </div>
  );
}
export function ErrorNotice({
  message,
  retry,
}: {
  message: string;
  retry?: () => void;
}) {
  return (
    <div className="notice error" role="alert">
      <span>{message}</span>
      {retry && (
        <button className="text-button" onClick={retry}>
          Try again
        </button>
      )}
    </div>
  );
}
export function OutcomeBadge({ status }: { status: Outcome }) {
  const label =
    {
      answered: "Answered",
      insufficient_context: "More context needed",
      generation_failed: "Response validation failed",
      no_context: "No matching context",
    }[status] || status;
  return (
    <span className={`badge ${status === "answered" ? "success" : "warning"}`}>
      {status === "answered" && <Icon name="check" size={14} />} {label}
    </span>
  );
}
export function Metric({
  label,
  value,
  detail,
}: {
  label: string;
  value: ReactNode;
  detail?: string;
}) {
  return (
    <div className="metric">
      <span>{label}</span>
      <strong>{value}</strong>
      {detail && <small>{detail}</small>}
    </div>
  );
}
