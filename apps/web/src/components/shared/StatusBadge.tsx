import { cn, humanize } from "@/lib/utils";

/** Restrained editorial tier treatment: Hot = lime dot/bar, Warm = muted amber, Cold = stone grey. */
export function TierBadge({ tier }: { tier: string | null | undefined }) {
  const t = (tier || "unscored").toLowerCase();
  const textTone: Record<string, string> = {
    hot: "border-[#171917]/20 bg-[#171917] text-[#F1F0EC] dark:border-lime/40 dark:bg-[#1E231A] dark:text-lime",
    warm: "border-[#C9B382] bg-[#F5EEDC] text-[#6B4A08] dark:border-[#6B5423] dark:bg-[#272011] dark:text-[#E8C87A]",
    cold: "border-border-strong bg-surface text-ink-muted",
    unscored: "border-border bg-transparent text-ink-subtle",
  };
  const dotTone: Record<string, string> = {
    hot: "bg-lime",
    warm: "bg-[#B5821A]",
    cold: "bg-ink-subtle",
    unscored: "border border-ink-subtle bg-transparent",
  };
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-control border px-2 py-0.5 font-mono text-[10px] font-medium uppercase tracking-wider whitespace-nowrap",
        textTone[t] || textTone.unscored
      )}
    >
      <span className={cn("h-1.5 w-1.5 rounded-full", dotTone[t] || dotTone.unscored)} />
      {t}
    </span>
  );
}

export function StatusPill({ status }: { status: string | null | undefined }) {
  const s = (status || "unknown").toLowerCase();
  const tone =
    s === "opted_out" || s === "blocked_opt_out" || s === "dlq" || s === "rejected"
      ? "border-red-300/80 bg-red-50 text-red-800 dark:border-red-900 dark:bg-red-950/40 dark:text-red-300"
      : s === "meeting_confirmed" || s === "sent" || s === "approved" || s === "completed" || s === "hot_meeting_workflow"
        ? "border-[#171917]/20 bg-lime/25 text-ink dark:border-lime/30 dark:bg-lime/15 dark:text-lime"
        : s === "awaiting_review" || s === "open" || s === "high" || s === "human_review"
          ? "border-[#C9B382] bg-[#F5EEDC] text-[#6B4A08] dark:border-[#6B5423] dark:bg-[#272011] dark:text-[#E8C87A]"
          : "border-border bg-surface text-ink-muted";

  return (
    <span
      className={cn(
        "inline-flex items-center rounded-control border px-1.5 py-0.5 font-mono text-[10px] uppercase tracking-wide whitespace-nowrap",
        tone
      )}
    >
      {humanize(s)}
    </span>
  );
}

export function Eyebrow({ children, dark = false }: { children: string; dark?: boolean }) {
  return (
    <div
      className={cn(
        "font-mono text-[10px] font-medium uppercase tracking-[0.14em]",
        dark ? "text-panel-muted" : "text-ink-subtle"
      )}
    >
      [ {children} ]
    </div>
  );
}
