import type { LucideIcon } from "lucide-react";
import Link from "next/link";

export function EmptyState({
  icon: Icon,
  title,
  description,
  actionHref,
  actionLabel,
}: {
  icon: LucideIcon;
  title: string;
  description: string;
  actionHref?: string;
  actionLabel?: string;
}) {
  return (
    <div className="flex flex-col items-center justify-center rounded-panel border border-dashed border-border-strong bg-card px-6 py-14 text-center">
      <div className="mb-3 flex h-9 w-9 items-center justify-center rounded-control border border-border bg-surface text-ink-muted">
        <Icon className="h-4 w-4" />
      </div>
      <h3 className="text-sm font-medium tracking-tight text-ink">{title}</h3>
      <p className="mt-1 max-w-md text-xs leading-relaxed text-ink-muted">{description}</p>
      {actionHref && actionLabel ? (
        <Link
          href={actionHref}
          className="mt-4 inline-flex items-center rounded-control bg-lime px-3.5 py-1.5 font-mono text-[11px] font-medium uppercase tracking-wide text-lime-ink transition hover:bg-lime-hover"
        >
          {actionLabel}
        </Link>
      ) : null}
    </div>
  );
}

export function ErrorBanner({ message }: { message: string }) {
  return (
    <div
      role="alert"
      className="rounded-panel border border-red-300 bg-red-50 px-4 py-3 font-mono text-[11px] text-red-900 dark:border-red-900 dark:bg-red-950/40 dark:text-red-200"
    >
      <span className="font-semibold uppercase tracking-wide">Error / </span>
      {message}
    </div>
  );
}
