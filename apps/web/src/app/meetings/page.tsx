"use client";

import { CalendarCheck, ExternalLink } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { EmptyState, ErrorBanner } from "@/components/shared/EmptyState";
import { Eyebrow, StatusPill, TierBadge } from "@/components/shared/StatusBadge";
import { api } from "@/lib/api";
import type { Meeting } from "@/lib/types";

export default function MeetingsPage() {
  const [meetings, setMeetings] = useState<Meeting[]>([]);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(() => {
    api
      .listMeetings()
      .then((res) => {
        setMeetings(res.data);
        setError(null);
      })
      .catch((err: Error) => setError(err.message));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function confirm(m: Meeting, start: string, end: string) {
    setBusyId(m.id);
    setError(null);
    try {
      await api.confirmMeeting(m.id, start, end);
      setNotice("Meeting confirmed idempotently via calendar adapter.");
      load();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusyId(null);
    }
  }

  async function cancel(m: Meeting) {
    setBusyId(m.id);
    setError(null);
    try {
      await api.cancelMeeting(m.id);
      setNotice("Meeting proposal cancelled and audited.");
      load();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusyId(null);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-border pb-6">
        <div>
          <Eyebrow>OPERATIONS / MEETINGS</Eyebrow>
          <h1 className="mt-2 text-3xl font-medium tracking-[-0.03em] text-ink">
            Meetings
          </h1>
          <p className="mt-1.5 text-sm text-ink-muted">
            Policy-gated discovery call workflows strictly reserved for qualified Hot leads (mock calendar adapter by default).
          </p>
        </div>
        <span className="font-mono text-[11px] uppercase tracking-wider text-ink-subtle tabular-nums">
          {meetings.length} total
        </span>
      </div>

      {error ? <ErrorBanner message={error} /> : null}
      {notice ? (
        <div className="rounded-panel border border-ink/20 bg-lime/20 px-4 py-2.5 font-mono text-[11px] text-ink dark:border-lime/30 dark:bg-lime/10 dark:text-lime">
          {notice}
        </div>
      ) : null}

      {meetings.length === 0 ? (
        <EmptyState
          icon={CalendarCheck}
          title="No meeting proposals yet"
          description="Qualified Hot leads with high confidence generate discovery call proposals and internal handoff briefs here."
          actionHref="/intake"
          actionLabel="Simulate Hot Lead"
        />
      ) : (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
          {meetings.map((m) => (
            <div key={m.id} className="rounded-panel border border-border bg-card">
              <div className="flex items-start justify-between gap-3 border-b border-border px-5 py-4">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <Link
                      href={`/leads/${m.lead_id}`}
                      className="text-sm font-medium text-ink hover:underline"
                    >
                      {m.lead?.full_name || "Hot Lead"}
                    </Link>
                    <TierBadge tier={m.lead?.current_tier || "hot"} />
                  </div>
                  <div className="mt-1 font-mono text-[10px] uppercase tracking-wider text-ink-subtle">
                    {m.lead?.company_name || m.lead?.primary_email || "—"} · Provider: {m.calendar_provider}
                  </div>
                </div>
                <StatusPill status={m.status} />
              </div>

              <div className="space-y-4 p-5">
                {m.handoff_brief ? (
                  <pre className="whitespace-pre-wrap rounded-control border border-border bg-surface/60 p-3 font-mono text-[10px] leading-relaxed text-ink-muted">
                    {m.handoff_brief}
                  </pre>
                ) : null}

                {m.status === "proposed" ? (
                  <div className="space-y-2">
                    <div className="font-mono text-[10px] uppercase tracking-wider text-ink-subtle">
                      Proposed Slots (UTC · Simulated Mock)
                    </div>
                    <div className="divide-y divide-border border border-border">
                      {m.proposed_slots.map((s) => (
                        <div
                          key={s.start}
                          className="flex items-center justify-between bg-canvas px-3.5 py-2 text-xs"
                        >
                          <span className="font-mono text-[11px] tabular-nums text-ink">
                            {new Date(s.start).toUTCString().replace(":00 GMT", " UTC")}
                          </span>
                          <button
                            type="button"
                            disabled={busyId === m.id}
                            onClick={() => confirm(m, s.start, s.end)}
                            className="rounded-control bg-lime px-2.5 py-1 font-mono text-[10px] font-medium uppercase tracking-wider text-lime-ink transition hover:bg-lime-hover disabled:opacity-50"
                          >
                            Confirm
                          </button>
                        </div>
                      ))}
                    </div>
                    <button
                      type="button"
                      disabled={busyId === m.id}
                      onClick={() => cancel(m)}
                      className="font-mono text-[10px] uppercase tracking-wider text-ink-subtle hover:text-red-700"
                    >
                      Cancel proposal
                    </button>
                  </div>
                ) : m.status === "confirmed" ? (
                  <div className="flex flex-wrap items-center justify-between gap-2 rounded-panel border border-panel-border bg-panel px-4 py-3 font-mono text-[11px] text-panel-ink">
                    <span className="tabular-nums">
                      <span className="text-lime">CONFIRMED / </span>
                      {m.scheduled_start ? new Date(m.scheduled_start).toUTCString() : "—"}
                    </span>
                    {m.booking_url ? (
                      <a
                        href={m.booking_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 text-lime hover:underline"
                      >
                        Booking <ExternalLink className="h-3 w-3" />
                      </a>
                    ) : null}
                  </div>
                ) : (
                  <div className="font-mono text-[11px] text-ink-subtle">
                    Status: {m.status}
                  </div>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
