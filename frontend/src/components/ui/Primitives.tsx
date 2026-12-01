import React from "react";
import { AlertOctagon, AlertTriangle, CheckCircle2, Clock, Info, ShieldAlert, XCircle } from "lucide-react";

export function Card({
  children,
  className = "",
}: {
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <div
      className={`rounded-lg border border-[var(--color-border)] bg-[var(--color-card)] p-4 shadow-sm transition-colors duration-200 ${className}`}
    >
      {children}
    </div>
  );
}

export function SectionHeader({
  title,
  subtitle,
  actions,
}: {
  title: string;
  subtitle?: string;
  actions?: React.ReactNode;
}) {
  return (
    <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
      <div>
        <h1 className="font-mono-tech text-xl font-semibold tracking-tight text-[var(--color-foreground)]">
          {title}
        </h1>
        {subtitle && (
          <p className="mt-1 text-sm text-[var(--color-muted-foreground)]">{subtitle}</p>
        )}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function StatCard({
  label,
  value,
  hint,
  icon,
  tone = "default",
}: {
  label: string;
  value: string | number;
  hint?: string;
  icon?: React.ReactNode;
  tone?: "default" | "critical" | "warning" | "ok";
}) {
  const toneBorder =
    tone === "critical"
      ? "border-l-4 border-l-red-600"
      : tone === "warning"
        ? "border-l-4 border-l-amber-600"
        : tone === "ok"
          ? "border-l-4 border-l-emerald-600"
          : "border-l-4 border-l-blue-600";

  return (
    <Card className={`${toneBorder} p-3.5`}>
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-medium uppercase tracking-wider text-[var(--color-muted-foreground)]">
          {label}
        </span>
        {icon && <span aria-hidden="true" className="text-[var(--color-secondary)]">{icon}</span>}
      </div>
      <div className="font-mono-tech mt-1.5 text-2xl font-bold text-[var(--color-foreground)]">
        {value}
      </div>
      {hint && <p className="mt-1 text-xs text-[var(--color-muted-foreground)]">{hint}</p>}
    </Card>
  );
}

export function SeverityBadge({ severity }: { severity: string }) {
  const norm = severity.toLowerCase();
  if (norm === "critical") {
    return (
      <span className="inline-flex items-center gap-1 rounded border border-red-500/40 bg-red-600/15 px-2 py-0.5 text-xs font-semibold text-red-700 dark:text-red-300">
        <AlertOctagon className="h-3.5 w-3.5" aria-hidden="true" />
        CRITICAL
      </span>
    );
  }
  if (norm === "high") {
    return (
      <span className="inline-flex items-center gap-1 rounded border border-amber-500/40 bg-amber-600/15 px-2 py-0.5 text-xs font-semibold text-amber-800 dark:text-amber-300">
        <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
        HIGH
      </span>
    );
  }
  if (norm === "moderate") {
    return (
      <span className="inline-flex items-center gap-1 rounded border border-blue-500/40 bg-blue-600/15 px-2 py-0.5 text-xs font-semibold text-blue-800 dark:text-blue-300">
        <Info className="h-3.5 w-3.5" aria-hidden="true" />
        MODERATE
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 rounded border border-emerald-500/40 bg-emerald-600/15 px-2 py-0.5 text-xs font-semibold text-emerald-800 dark:text-emerald-300">
      <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
      {severity.toUpperCase()}
    </span>
  );
}

export function VerificationBadge({ status }: { status: string }) {
  if (status === "verified") {
    return (
      <span className="inline-flex items-center gap-1 rounded border border-emerald-500/40 bg-emerald-600/15 px-2 py-0.5 text-xs font-semibold text-emerald-800 dark:text-emerald-300">
        <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
        VERIFIED
      </span>
    );
  }
  if (status === "rejected") {
    return (
      <span className="inline-flex items-center gap-1 rounded border border-red-500/40 bg-red-600/15 px-2 py-0.5 text-xs font-semibold text-red-700 dark:text-red-300">
        <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
        REJECTED
      </span>
    );
  }
  if (status === "needs_review") {
    return (
      <span className="inline-flex items-center gap-1 rounded border border-amber-500/40 bg-amber-600/15 px-2 py-0.5 text-xs font-semibold text-amber-800 dark:text-amber-300">
        <ShieldAlert className="h-3.5 w-3.5" aria-hidden="true" />
        NEEDS REVIEW
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 rounded border border-amber-500/40 bg-amber-500/10 px-2 py-0.5 text-xs font-semibold text-amber-800 dark:text-amber-300">
      <Clock className="h-3.5 w-3.5" aria-hidden="true" />
      PENDING VERIFICATION
    </span>
  );
}

export class ErrorBoundary extends React.Component<
  { children: React.ReactNode },
  { hasError: boolean; message: string }
> {
  constructor(props: { children: React.ReactNode }) {
    super(props);
    this.state = { hasError: false, message: "" };
  }

  static getDerivedStateFromError(error: Error) {
    return { hasError: true, message: error.message };
  }

  render() {
    if (this.state.hasError) {
      return (
        <div role="alert" className="m-6 rounded-lg border border-red-500 bg-red-950/20 p-6 text-red-200">
          <h2 className="font-mono-tech text-lg font-bold">Interface Error</h2>
          <p className="mt-2 text-sm">{this.state.message}</p>
        </div>
      );
    }
    return this.props.children;
  }
}
