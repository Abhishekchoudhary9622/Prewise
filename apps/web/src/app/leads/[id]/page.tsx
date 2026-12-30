"use client";

import { ArrowLeft, Ban, CalendarPlus, RefreshCw, Send, ShieldAlert } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { CountUp } from "@/components/motion/CountUp";
import { Reveal } from "@/components/motion/Reveal";
import { SpotlightPanel } from "@/components/motion/SpotlightPanel";
import { ErrorBanner } from "@/components/shared/EmptyState";
import { Eyebrow, StatusPill, TierBadge } from "@/components/shared/StatusBadge";
import { api } from "@/lib/api";
import type { LeadDetailResponse, TimelineEvent } from "@/lib/types";
import { cn, formatPct, formatRelativeTime, formatUsd, humanize } from "@/lib/utils";

const SIGNAL_FIELDS: { key: string; label: string; factorKey: string }[] = [
  { key: "business_need_summary", label: "Need / Problem", factorKey: "need_clarity" },
  { key: "budget_raw_text", label: "Budget", factorKey: "budget_fit" },
  { key: "timeline_raw_text", label: "Timeline", factorKey: "timeline_urgency" },
  { key: "role_title", label: "Decision-Maker", factorKey: "authority" },
  { key: "company_name", label: "Company Fit", factorKey: "company_fit" },
  { key: "engagement_intent", label: "Engagement", factorKey: "engagement_intent" },
];

export default function LeadDetailPage() {
  const params = useParams<{ id: string }>();
  const leadId = params.id;
  const [detail, setDetail] = useState<LeadDetailResponse | null>(null);
  const [timeline, setTimeline] = useState<TimelineEvent[]>([]);
  const [reply, setReply] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(() => {
    Promise.all([api.leadDetail(leadId), api.leadTimeline(leadId)])
      .then(([d, t]) => {
        setDetail(d);
        setTimeline(t.events);
        setError(null);
      })
      .catch((err: Error) => setError(err.message));
  }, [leadId]);

  useEffect(() => {
    load();
  }, [load]);

  async function handleReply(e: React.FormEvent) {
    e.preventDefault();
    if (!reply.trim() || !detail) return;
    setBusy(true);
    setError(null);
    try {
      await api.sendManualMessage(leadId, reply.trim(), detail.lead.primary_email ? "email" : "instagram");
      setReply("");
      setNotice("Message recorded and appended to audit ledger.");
      load();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function handleOptOut() {
    setBusy(true);
    setError(null);
    try {
      const res = await api.optOutLead(leadId, "manual_operator_opt_out");
      setNotice(`Opt-out enforced. Cancelled ${res.cancelled_jobs} pending outbound job(s).`);
      load();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function handleProposeMeeting() {
    setBusy(true);
    setError(null);
    try {
      await api.proposeMeeting(leadId);
      setNotice("Discovery call slots proposed for Hot lead.");
      load();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function handleReprocess() {
    setBusy(true);
    setError(null);
    try {
      await api.reprocessLead(leadId);
      setNotice("Qualification re-executed; historical run preserved.");
      load();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  if (!detail && !error) {
    return <div className="h-[460px] animate-pulse rounded-panel border border-border bg-card" />;
  }

  const lead = detail?.lead;
  const score = detail?.latest_score;
  const run = detail?.latest_run;
  const routing = detail?.latest_routing;
  const extracted = (run?.extracted_fields || {}) as Record<string, unknown>;
  const factorByKey = new Map((score?.factor_breakdown || []).map((f) => [f.factor, f]));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          href="/leads"
          className="inline-flex items-center gap-1.5 font-mono text-[11px] uppercase tracking-wider text-ink-muted hover:text-ink"
        >
          <ArrowLeft className="h-3.5 w-3.5" /> Leads
        </Link>
        {lead ? (
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={busy}
              onClick={handleReprocess}
              className="inline-flex h-8 items-center gap-1.5 rounded-control border border-border-strong bg-card px-3 font-mono text-[10px] uppercase tracking-wider text-ink transition hover:bg-surface disabled:opacity-50"
            >
              <RefreshCw className="h-3 w-3" /> Reprocess
            </button>
            {!lead.opt_out && lead.current_tier === "hot" ? (
              <button
                type="button"
                disabled={busy}
                onClick={handleProposeMeeting}
                className="inline-flex h-8 items-center gap-1.5 rounded-control bg-lime px-3 font-mono text-[10px] font-medium uppercase tracking-wider text-lime-ink transition hover:bg-lime-hover disabled:opacity-50"
              >
                <CalendarPlus className="h-3 w-3" /> Propose Meeting
              </button>
            ) : null}
            {!lead.opt_out ? (
              <button
                type="button"
                disabled={busy}
                onClick={handleOptOut}
                className="inline-flex h-8 items-center gap-1.5 rounded-control border border-red-300 bg-card px-3 font-mono text-[10px] uppercase tracking-wider text-red-700 transition hover:bg-red-50 disabled:opacity-50 dark:border-red-900 dark:text-red-300"
              >
                <Ban className="h-3 w-3" /> Opt Out
              </button>
            ) : null}
          </div>
        ) : null}
      </div>

      {error ? <ErrorBanner message={error} /> : null}
      {notice ? (
        <div className="rounded-panel border border-ink/20 bg-lime/20 px-4 py-2.5 font-mono text-[11px] text-ink dark:border-lime/30 dark:bg-lime/10 dark:text-lime">
          {notice}
        </div>
      ) : null}

      {lead ? (
        <>
          {/* Identity Header */}
          <div className="border-b border-border pb-5">
            <Eyebrow>{`LEAD INTELLIGENCE / ${lead.id.slice(0, 8)}`}</Eyebrow>
            <div className="mt-2 flex flex-wrap items-center gap-3">
              <h1 className="text-3xl font-medium tracking-[-0.03em] text-ink">
                {lead.full_name || "Unnamed Lead"}
              </h1>
              <TierBadge tier={lead.current_tier} />
              <StatusPill status={lead.status} />
            </div>
            <div className="mt-2 flex flex-wrap gap-x-5 gap-y-1 font-mono text-[11px] text-ink-muted">
              <span>{lead.company_name || "Unknown company"}</span>
              <span>{lead.primary_email || "No email"}</span>
              <span>{lead.primary_phone || "No phone"}</span>
              <span className="uppercase">{humanize(lead.source_channel)}</span>
            </div>
          </div>

          {lead.opt_out ? (
            <div className="flex items-center gap-2.5 rounded-panel border border-red-300 bg-red-50 px-4 py-3 text-xs text-red-900 dark:border-red-900 dark:bg-red-950/40 dark:text-red-200">
              <Ban className="h-4 w-4 shrink-0" />
              <span>
                <strong className="font-mono uppercase">Opt-out suppression active:</strong> Automated follow-ups, booking links, and manual replies are hard-blocked across all 3 safety gates.
              </span>
            </div>
          ) : null}

          {run && run.injection_risk_score >= 0.4 ? (
            <div className="flex items-center gap-2.5 rounded-panel border border-[#C9B382] bg-[#F5EEDC] px-4 py-3 text-xs text-[#6B4A08] dark:border-[#6B5423] dark:bg-[#272011] dark:text-[#E8C87A]">
              <ShieldAlert className="h-4 w-4 shrink-0" />
              <span>
                <strong className="font-mono uppercase">Injection signal ({Math.round(run.injection_risk_score * 100)}%):</strong>{" "}
                <span className="font-mono">{run.injection_flags.join(", ")}</span>
              </span>
            </div>
          ) : null}

          {/* Primary Dark Score Panel */}
          <Reveal delay={60}>
          <SpotlightPanel className="grid grid-cols-1 divide-y divide-panel-border lg:grid-cols-12 lg:divide-x lg:divide-y-0">
            <div className="flex flex-col justify-between p-6 lg:col-span-4">
              <Eyebrow dark>DETERMINISTIC SCORE</Eyebrow>
              <div className="mt-4 flex items-baseline gap-2">
                <span className="font-mono text-6xl font-medium leading-none tracking-tight tabular-nums text-panel-ink">
                  {lead.current_score !== null ? <CountUp value={lead.current_score} /> : "—"}
                </span>
                <span className="font-mono text-sm text-panel-muted">/ 100</span>
              </div>
              <div className="mt-5">
                <div className="flex justify-between font-mono text-[10px] uppercase tracking-wider text-panel-muted">
                  <span>Confidence</span>
                  <span className="text-lime tabular-nums">
                    {lead.current_confidence !== null ? (
                      <CountUp value={Math.round(lead.current_confidence * 100)} suffix="%" />
                    ) : (
                      "—"
                    )}
                  </span>
                </div>
                <div className="mt-1.5 h-1.5 w-full overflow-hidden bg-[#2B2F2B]">
                  <div
                    className="bar-fill h-full bg-lime"
                    style={{ width: `${Math.round((lead.current_confidence ?? 0) * 100)}%` }}
                  />
                </div>
              </div>
            </div>

            <div className="flex flex-col justify-between p-6 lg:col-span-8">
              <div>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <Eyebrow dark>EXPLANATION & ROUTING</Eyebrow>
                  <span className="font-mono text-[10px] text-panel-muted">
                    {score?.rubric_version || "unscored"} · {routing?.rule_version || "—"}
                  </span>
                </div>
                <p className="mt-3 text-sm leading-relaxed text-panel-ink/90">
                  {score?.explanation || "This lead short-circuited prior to scoring (opt-out, escalation, or injection gate)."}
                </p>
              </div>
              {routing ? (
                <div className="mt-6 flex flex-wrap items-center justify-between gap-3 border-t border-panel-border pt-4">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-[10px] uppercase tracking-wider text-panel-muted">Route:</span>
                    <span className="rounded-control border border-lime/40 bg-lime/15 px-2 py-0.5 font-mono text-[10px] uppercase text-lime">
                      {humanize(routing.route)}
                    </span>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {routing.allowed_actions.map((a) => (
                      <span
                        key={a}
                        className="rounded-control border border-panel-border bg-panel-elevated px-2 py-0.5 font-mono text-[10px] text-panel-muted"
                      >
                        {a}
                      </span>
                    ))}
                  </div>
                </div>
              ) : null}
            </div>
          </SpotlightPanel>
          </Reveal>

          {/* Two-column workspace: Verified Evidence Grid vs Thread & Timeline */}
          <Reveal delay={130}>
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            {/* Evidence & Signals */}
            <div className="space-y-6 lg:col-span-5">
              <div className="rounded-panel border border-border bg-card">
                <div className="flex items-center justify-between border-b border-border px-5 py-3.5">
                  <Eyebrow>EXTRACTED SIGNALS & EVIDENCE</Eyebrow>
                  <span className="font-mono text-[10px] text-ink-subtle">
                    {run ? `${formatPct(run.evidence_grounding_ratio)} grounded` : "—"}
                  </span>
                </div>
                <div className="divide-y divide-border">
                  {SIGNAL_FIELDS.map((sf) => {
                    const f = factorByKey.get(sf.factorKey);
                    const rawVal = extracted[sf.key] ?? f?.value;
                    const isUnknown =
                      !rawVal || rawVal === "unknown" || rawVal === "unclear" || rawVal === "unverified";
                    return (
                      <div key={sf.key} className="px-5 py-3.5">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-mono text-[10px] uppercase tracking-wider text-ink-subtle">
                            {sf.label}
                          </span>
                          <span className="flex items-center gap-2">
                            {isUnknown ? (
                              <span className="font-mono text-[9px] uppercase text-ink-subtle">Unknown</span>
                            ) : (
                              <span className="flex items-center gap-1 font-mono text-[9px] uppercase text-ink">
                                <span className="h-1.5 w-1.5 rounded-full bg-lime ring-1 ring-ink/20" />
                                Verified
                              </span>
                            )}
                            {f ? (
                              <span className="font-mono text-[11px] font-medium tabular-nums text-ink">
                                {f.points}/{f.max}
                              </span>
                            ) : null}
                          </span>
                        </div>
                        <div className={cn("mt-1 text-xs", isUnknown ? "italic text-ink-subtle" : "font-medium text-ink")}>
                          {isUnknown ? "Not provided" : String(rawVal)}
                        </div>
                        {f?.evidence ? (
                          <blockquote className="mt-1.5 border-l-2 border-lime pl-2.5 font-mono text-[10px] leading-relaxed text-ink-muted">
                            &ldquo;{f.evidence}&rdquo;
                          </blockquote>
                        ) : null}
                      </div>
                    );
                  })}
                </div>
              </div>

              {run ? (
                <div className="rounded-panel border border-border bg-card p-5">
                  <Eyebrow>QUALIFICATION RUN TELEMETRY</Eyebrow>
                  <dl className="mt-3 grid grid-cols-2 gap-y-2.5 font-mono text-[11px]">
                    <dt className="text-ink-subtle">Provider</dt>
                    <dd className="text-right uppercase text-ink">{run.model_provider}</dd>
                    <dt className="text-ink-subtle">Model</dt>
                    <dd className="truncate text-right text-ink">{run.model_name}</dd>
                    <dt className="text-ink-subtle">Prompt / Hash</dt>
                    <dd className="text-right text-ink">
                      {run.prompt_version} · {run.prompt_hash.slice(0, 8)}
                    </dd>
                    <dt className="text-ink-subtle">Tokens (in/out)</dt>
                    <dd className="text-right tabular-nums text-ink">
                      {run.input_tokens} / {run.output_tokens}
                    </dd>
                    <dt className="text-ink-subtle">Latency</dt>
                    <dd className="text-right tabular-nums text-ink">{run.latency_ms} ms</dd>
                    <dt className="text-ink-subtle">Est. Cost</dt>
                    <dd className="text-right tabular-nums text-ink">{formatUsd(run.estimated_cost_usd)}</dd>
                  </dl>
                </div>
              ) : null}
            </div>

            {/* Conversation + Activity Timeline */}
            <div className="space-y-6 lg:col-span-7">
              <div className="rounded-panel border border-border bg-card">
                <div className="border-b border-border px-5 py-3.5">
                  <Eyebrow>CONVERSATION THREAD</Eyebrow>
                </div>
                <div className="max-h-[420px] space-y-3 overflow-y-auto p-5">
                  {detail.messages.map((m) => (
                    <div
                      key={m.id}
                      className={cn(
                        "rounded-panel border p-3.5",
                        m.direction === "inbound"
                          ? "mr-6 border-border bg-surface/60"
                          : "ml-6 border-panel-border bg-panel text-panel-ink"
                      )}
                    >
                      <div
                        className={cn(
                          "mb-1.5 flex items-center justify-between font-mono text-[9px] uppercase tracking-wider",
                          m.direction === "inbound" ? "text-ink-subtle" : "text-panel-muted"
                        )}
                      >
                        <span>
                          {m.sender_type} · {m.channel}
                        </span>
                        <span>{formatRelativeTime(m.created_at)}</span>
                      </div>
                      <p className="whitespace-pre-wrap text-xs leading-relaxed">{m.body}</p>
                    </div>
                  ))}
                </div>
                <form onSubmit={handleReply} className="flex gap-2 border-t border-border p-3.5">
                  <input
                    disabled={lead.opt_out || busy}
                    value={reply}
                    onChange={(e) => setReply(e.target.value)}
                    placeholder={
                      lead.opt_out
                        ? "Blocked — lead has opted out"
                        : "Send manual operator reply..."
                    }
                    className="flex-1 rounded-control border border-border-strong bg-canvas px-3 py-2 text-xs text-ink outline-none disabled:opacity-50"
                  />
                  <button
                    type="submit"
                    disabled={lead.opt_out || busy || !reply.trim()}
                    className="inline-flex items-center gap-1.5 rounded-control bg-lime px-3.5 py-2 font-mono text-[10px] font-medium uppercase tracking-wider text-lime-ink transition hover:bg-lime-hover disabled:opacity-40"
                  >
                    <Send className="h-3 w-3" /> Send
                  </button>
                </form>
              </div>

              <div className="rounded-panel border border-border bg-card">
                <div className="border-b border-border px-5 py-3.5">
                  <Eyebrow>ACTIVITY & AUDIT TIMELINE</Eyebrow>
                </div>
                <div className="divide-y divide-border">
                  {timeline.slice(0, 20).map((ev, idx) => (
                    <div key={`${ev.kind}-${idx}`} className="flex items-start justify-between gap-4 px-5 py-3 text-xs">
                      <div className="min-w-0">
                        <span className="font-mono text-[10px] uppercase tracking-wider text-ink">
                          {ev.kind.replace(/_/g, " ")}
                        </span>
                        <span className="ml-2.5 text-ink-muted">
                          {String(
                            ev.data.action ||
                              ev.data.route ||
                              ev.data.explanation ||
                              ev.data.body ||
                              ev.data.status ||
                              ""
                          ).slice(0, 100)}
                        </span>
                      </div>
                      <span className="shrink-0 font-mono text-[10px] text-ink-subtle">
                        {formatRelativeTime(ev.ts)}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
          </Reveal>
        </>
      ) : null}
    </div>
  );
}
