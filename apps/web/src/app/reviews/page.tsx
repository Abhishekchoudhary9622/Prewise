"use client";

import { CheckCircle2, ShieldAlert, XCircle } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { EmptyState, ErrorBanner } from "@/components/shared/EmptyState";
import { Eyebrow, StatusPill, TierBadge } from "@/components/shared/StatusBadge";
import { api } from "@/lib/api";
import type { LeadDetailResponse, ReviewTask } from "@/lib/types";
import { cn, formatRelativeTime, humanize } from "@/lib/utils";

export default function ReviewsPage() {
  const [tasks, setTasks] = useState<ReviewTask[]>([]);
  const [filter, setFilter] = useState<"open" | "">("open");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [selectedDetail, setSelectedDetail] = useState<LeadDetailResponse | null>(null);
  const [overrideTier, setOverrideTier] = useState<"hot" | "warm" | "cold">("warm");
  const [overrideReason, setOverrideReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(() => {
    api
      .listReviews(filter || undefined)
      .then((res) => {
        setTasks(res.data);
        setSelectedId((prev) =>
          prev && res.data.some((t) => t.id === prev) ? prev : res.data[0]?.id || null
        );
        setError(null);
      })
      .catch((err: Error) => setError(err.message));
  }, [filter]);

  useEffect(() => {
    load();
  }, [load]);

  const activeTask = tasks.find((t) => t.id === selectedId) || null;

  useEffect(() => {
    if (!activeTask) {
      setSelectedDetail(null);
      return;
    }
    api
      .leadDetail(activeTask.lead_id)
      .then((d) => setSelectedDetail(d))
      .catch(() => setSelectedDetail(null));
  }, [activeTask]);

  async function act(fn: () => Promise<unknown>, okMsg: string) {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await fn();
      setNotice(okMsg);
      setOverrideReason("");
      load();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-border pb-6">
        <div>
          <Eyebrow>OPERATIONS / HUMAN REVIEW</Eyebrow>
          <h1 className="mt-2 text-3xl font-medium tracking-[-0.03em] text-ink">
            Human Review Queue
          </h1>
          <p className="mt-1.5 text-sm text-ink-muted">
            Deterministic escalation workspace for injection alerts, complaints, low-confidence scores, and audited overrides.
          </p>
        </div>
        <div className="flex border border-border bg-card">
          {[
            { key: "open" as const, label: "Open" },
            { key: "" as const, label: "All" },
          ].map((tab) => (
            <button
              key={tab.label}
              type="button"
              onClick={() => setFilter(tab.key)}
              className={cn(
                "border-r border-border px-3.5 py-2 font-mono text-[10px] uppercase tracking-wider last:border-r-0",
                filter === tab.key
                  ? "bg-[#171917] text-lime dark:bg-lime dark:text-[#171917]"
                  : "text-ink-muted hover:bg-surface"
              )}
            >
              {tab.label}
            </button>
          ))}
        </div>
      </div>

      {error ? <ErrorBanner message={error} /> : null}
      {notice ? (
        <div className="rounded-panel border border-ink/20 bg-lime/20 px-4 py-2.5 font-mono text-[11px] text-ink dark:border-lime/30 dark:bg-lime/10 dark:text-lime">
          {notice}
        </div>
      ) : null}

      {tasks.length === 0 ? (
        <EmptyState
          icon={ShieldAlert}
          title="Review queue is clear"
          description="Leads flagged by injection scanners, complaints, human-handoff requests, low confidence, or exhausted retries appear here."
          actionHref="/intake"
          actionLabel="Simulate Escalation"
        />
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* Queue list */}
          <div className="overflow-hidden rounded-panel border border-border bg-card lg:col-span-5">
            <div className="border-b border-border bg-surface/60 px-4 py-2.5 font-mono text-[10px] uppercase tracking-wider text-ink-subtle">
              Queue ({tasks.length})
            </div>
            <div className="divide-y divide-border">
              {tasks.map((task) => {
                const selected = task.id === selectedId;
                return (
                  <button
                    key={task.id}
                    type="button"
                    onClick={() => setSelectedId(task.id)}
                    className={cn(
                      "block w-full px-4 py-3.5 text-left transition",
                      selected
                        ? "border-l-2 border-l-lime bg-surface"
                        : "border-l-2 border-l-transparent hover:bg-surface/50"
                    )}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate text-xs font-medium text-ink">
                        {task.lead?.full_name || "Escalated Lead"}
                      </span>
                      <StatusPill status={task.priority} />
                    </div>
                    <div className="mt-1 flex items-center justify-between gap-2 font-mono text-[10px] text-ink-subtle">
                      <span className="uppercase">{humanize(task.task_type)}</span>
                      <span>{formatRelativeTime(task.created_at)}</span>
                    </div>
                    <div className="mt-2 flex items-center gap-2">
                      <TierBadge tier={task.lead?.current_tier || task.proposed_payload.tier} />
                      <StatusPill status={task.status} />
                    </div>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Focused Review Workspace */}
          {activeTask ? (
            <div className="space-y-4 rounded-panel border border-border bg-card p-6 lg:col-span-7">
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border pb-4">
                <div>
                  <Eyebrow>{`REVIEW TASK / ${activeTask.id.slice(0, 8)}`}</Eyebrow>
                  <div className="mt-1.5 flex flex-wrap items-center gap-2.5">
                    <Link
                      href={`/leads/${activeTask.lead_id}`}
                      className="text-xl font-medium tracking-tight text-ink hover:underline"
                    >
                      {activeTask.lead?.full_name || "Escalated Lead"}
                    </Link>
                    <StatusPill status={activeTask.priority} />
                    <StatusPill status={activeTask.status} />
                  </div>
                  <div className="mt-1 font-mono text-[11px] text-ink-muted">
                    Reason: {humanize(activeTask.task_type)} · Owner:{" "}
                    {activeTask.reviewer_id || "Unassigned"} · Waiting:{" "}
                    {formatRelativeTime(activeTask.created_at)}
                  </div>
                </div>
              </div>

              {/* Risk / Flags */}
              {activeTask.proposed_payload.injection_flags?.length ? (
                <div className="rounded-panel border border-panel-border bg-panel p-3.5 font-mono text-[11px] text-panel-ink">
                  <span className="text-lime">RISK FLAGS / </span>
                  {activeTask.proposed_payload.injection_flags.join(", ")}
                </div>
              ) : null}

              {/* Original inbound message */}
              <div>
                <Eyebrow>ORIGINAL MESSAGE</Eyebrow>
                <div className="mt-2 rounded-panel border border-border bg-surface/60 p-3.5 text-xs leading-relaxed text-ink">
                  {selectedDetail?.messages?.find((m) => m.direction === "inbound")?.body ||
                    "Loading message context..."}
                </div>
              </div>

              {/* Routing reasons / Agent recommendation */}
              <div>
                <Eyebrow>RECOMMENDATION & REASONS</Eyebrow>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {(activeTask.proposed_payload.reasons || []).map((r) => (
                    <span
                      key={r}
                      className="rounded-control border border-border bg-surface px-2 py-0.5 font-mono text-[10px] text-ink-muted"
                    >
                      {r}
                    </span>
                  ))}
                </div>
                {activeTask.proposed_payload.draft_message ? (
                  <div className="mt-3 rounded-panel border border-border bg-canvas p-3 text-xs text-ink-muted">
                    <span className="mb-1 block font-mono text-[9px] uppercase text-ink-subtle">
                      Proposed Draft
                    </span>
                    {activeTask.proposed_payload.draft_message}
                  </div>
                ) : null}
              </div>

              {/* Operator Controls */}
              {activeTask.status === "open" ? (
                <div className="space-y-4 border-t border-border pt-4">
                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() =>
                        act(
                          () => api.approveReview(activeTask.id, undefined, "Approved in review workspace"),
                          "Task approved and routed through policy checks."
                        )
                      }
                      className="inline-flex h-9 items-center gap-1.5 rounded-control bg-lime px-4 font-mono text-[11px] font-medium uppercase tracking-wider text-lime-ink transition hover:bg-lime-hover disabled:opacity-50"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" /> Approve
                    </button>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() =>
                        act(
                          () => api.rejectReview(activeTask.id, "Rejected in review workspace"),
                          "Task rejected and logged to audit ledger."
                        )
                      }
                      className="inline-flex h-9 items-center gap-1.5 rounded-control border border-border-strong bg-card px-4 font-mono text-[11px] uppercase tracking-wider text-ink transition hover:bg-surface disabled:opacity-50"
                    >
                      <XCircle className="h-3.5 w-3.5" /> Reject
                    </button>
                  </div>

                  <div className="flex flex-wrap items-center gap-2 border-t border-border pt-4">
                    <span className="font-mono text-[10px] uppercase tracking-wider text-ink-subtle">
                      Override Tier:
                    </span>
                    <select
                      aria-label="Override tier"
                      value={overrideTier}
                      onChange={(e) => setOverrideTier(e.target.value as "hot" | "warm" | "cold")}
                      className="h-8 rounded-control border border-border-strong bg-canvas px-2 font-mono text-[11px]"
                    >
                      <option value="hot">HOT</option>
                      <option value="warm">WARM</option>
                      <option value="cold">COLD</option>
                    </select>
                    <input
                      value={overrideReason}
                      onChange={(e) => setOverrideReason(e.target.value)}
                      placeholder="Mandatory audit reason (min 5 chars)..."
                      className="h-8 min-w-[200px] flex-1 rounded-control border border-border-strong bg-canvas px-2.5 text-xs outline-none"
                    />
                    <button
                      type="button"
                      disabled={busy || overrideReason.trim().length < 5}
                      onClick={() =>
                        act(
                          () => api.overrideReview(activeTask.id, overrideTier, overrideReason.trim()),
                          "Audited tier override recorded."
                        )
                      }
                      className="h-8 rounded-control border border-ink bg-[#171917] px-3 font-mono text-[10px] uppercase tracking-wider text-[#F1F0EC] disabled:opacity-40 dark:border-lime dark:bg-lime dark:text-[#171917]"
                    >
                      Apply
                    </button>
                  </div>
                </div>
              ) : (
                <div className="border-t border-border pt-3 font-mono text-[11px] text-ink-subtle">
                  Resolved by {activeTask.reviewer_id || "operator"} — {activeTask.reviewer_notes || "no notes"}
                </div>
              )}
            </div>
          ) : null}
        </div>
      )}
    </div>
  );
}
