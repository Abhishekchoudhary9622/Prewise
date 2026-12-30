"use client";

import { ChevronDown, ChevronRight, RotateCcw } from "lucide-react";
import Link from "next/link";
import { Fragment, useCallback, useEffect, useState } from "react";
import { ErrorBanner } from "@/components/shared/EmptyState";
import { Eyebrow, StatusPill } from "@/components/shared/StatusBadge";
import { api } from "@/lib/api";
import type { AuditLog, FollowUpJob } from "@/lib/types";
import { formatRelativeTime } from "@/lib/utils";

export default function AuditPage() {
  const [logs, setLogs] = useState<AuditLog[]>([]);
  const [dlqJobs, setDlqJobs] = useState<FollowUpJob[]>([]);
  const [actionFilter, setActionFilter] = useState("");
  const [actorFilter, setActorFilter] = useState("");
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    Promise.all([
      api.auditLogs({
        action: actionFilter.trim() || undefined,
        actor_type: actorFilter || undefined,
        limit: 120,
      }),
      api.dlq(),
    ])
      .then(([al, d]) => {
        setLogs(al.data);
        setDlqJobs(d.follow_up_jobs);
        setError(null);
      })
      .catch((err: Error) => setError(err.message));
  }, [actionFilter, actorFilter]);

  useEffect(() => {
    const t = setTimeout(load, 150);
    return () => clearTimeout(t);
  }, [load]);

  async function retry(jobId: string) {
    try {
      await api.retryJob(jobId);
      load();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-border pb-6">
        <div>
          <Eyebrow>OBSERVABILITY / AUDIT & ACTIVITY</Eyebrow>
          <h1 className="mt-2 text-3xl font-medium tracking-[-0.03em] text-ink">
            Audit &amp; Activity
          </h1>
          <p className="mt-1.5 text-sm text-ink-muted">
            Append-only execution ledger enforced by PostgreSQL immutability triggers, with DLQ recovery controls.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Filter by actor type"
            value={actorFilter}
            onChange={(e) => setActorFilter(e.target.value)}
            className="h-9 rounded-control border border-border-strong bg-card px-2.5 font-mono text-[11px] outline-none"
          >
            <option value="">All actors</option>
            <option value="agent">agent</option>
            <option value="webhook">webhook</option>
            <option value="worker">worker</option>
            <option value="operator">operator</option>
            <option value="system">system</option>
          </select>
          <input
            value={actionFilter}
            onChange={(e) => setActionFilter(e.target.value)}
            placeholder="Filter action..."
            className="h-9 w-52 rounded-control border border-border-strong bg-card px-3 font-mono text-[11px] outline-none placeholder:text-ink-subtle"
          />
        </div>
      </div>

      {error ? <ErrorBanner message={error} /> : null}

      {dlqJobs.length > 0 ? (
        <div className="rounded-panel border border-red-300 bg-card dark:border-red-900">
          <div className="border-b border-border bg-red-50/70 px-5 py-2.5 font-mono text-[10px] font-medium uppercase tracking-wider text-red-900 dark:bg-red-950/30 dark:text-red-300">
            Dead-Letter Outbox Jobs ({dlqJobs.length})
          </div>
          <div className="divide-y divide-border">
            {dlqJobs.map((job) => (
              <div key={job.id} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3 text-xs">
                <div>
                  <span className="font-mono text-[11px] font-medium text-ink">{job.job_type}</span>
                  <span className="ml-2 font-mono text-[10px] text-ink-subtle">
                    {job.last_error || "unknown error"}
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => retry(job.id)}
                  className="inline-flex items-center gap-1 rounded-control bg-lime px-2.5 py-1 font-mono text-[10px] font-medium uppercase tracking-wider text-lime-ink"
                >
                  <RotateCcw className="h-3 w-3" /> Retry
                </button>
              </div>
            ))}
          </div>
        </div>
      ) : null}

      <div className="overflow-hidden rounded-panel border border-border bg-card">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-border bg-surface/60 font-mono text-[10px] uppercase tracking-wider text-ink-subtle">
                <th className="w-8 px-3 py-3 font-normal" />
                <th className="px-3 py-3 font-normal">Timestamp</th>
                <th className="px-3 py-3 font-normal">Event</th>
                <th className="px-3 py-3 font-normal">Lead</th>
                <th className="px-3 py-3 font-normal">Actor</th>
                <th className="px-3 py-3 font-normal">Action</th>
                <th className="px-4 py-3 text-right font-normal">Correlation ID</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border font-mono text-[11px]">
              {logs.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-5 py-12 text-center text-xs text-ink-subtle">
                    No audit events recorded yet.
                  </td>
                </tr>
              ) : (
                logs.map((a) => {
                  const open = expandedId === a.id;
                  return (
                    <Fragment key={a.id}>
                      <tr
                        onClick={() => setExpandedId(open ? null : a.id)}
                        className="cursor-pointer transition hover:bg-surface/50"
                      >
                        <td className="px-3 py-2.5 text-ink-subtle">
                          {open ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
                        </td>
                        <td className="px-3 py-2.5 text-[10px] text-ink-subtle whitespace-nowrap">
                          {formatRelativeTime(a.created_at)}
                        </td>
                        <td className="px-3 py-2.5 text-[10px] text-ink-subtle tabular-nums">
                          {a.id.slice(0, 8)}
                        </td>
                        <td className="px-3 py-2.5 text-[10px]">
                          {a.lead_id ? (
                            <Link
                              href={`/leads/${a.lead_id}`}
                              onClick={(e) => e.stopPropagation()}
                              className="text-ink underline decoration-lime decoration-2 underline-offset-2 hover:text-ink"
                            >
                              {a.lead_id.slice(0, 8)}
                            </Link>
                          ) : (
                            <span className="text-ink-subtle">—</span>
                          )}
                        </td>
                        <td className="px-3 py-2.5">
                          <StatusPill status={a.actor_type} />
                        </td>
                        <td className="px-3 py-2.5 font-medium text-ink">{a.action}</td>
                        <td className="px-4 py-2.5 text-right text-[10px] text-ink-subtle">
                          {a.correlation_id}
                        </td>
                      </tr>
                      {open ? (
                        <tr className="bg-panel text-panel-ink">
                          <td colSpan={7} className="px-6 py-4">
                            <div className="mb-2 font-mono text-[9px] uppercase tracking-wider text-lime">
                              Event Payload / {a.entity_type} · {a.actor_id}
                            </div>
                            <pre className="overflow-x-auto font-mono text-[10px] leading-relaxed text-panel-ink/90">
                              {JSON.stringify(
                                {
                                  before_state: a.before_state,
                                  after_state: a.after_state,
                                  metadata: a.metadata,
                                },
                                null,
                                2
                              )}
                            </pre>
                          </td>
                        </tr>
                      ) : null}
                    </Fragment>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
