"use client";

import { ArrowUpRight, Inbox, ShieldAlert } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { CountUp } from "@/components/motion/CountUp";
import { Reveal } from "@/components/motion/Reveal";
import { SpotlightPanel } from "@/components/motion/SpotlightPanel";
import { StippleField } from "@/components/motion/StippleField";
import { EmptyState, ErrorBanner } from "@/components/shared/EmptyState";
import { Eyebrow, StatusPill, TierBadge } from "@/components/shared/StatusBadge";
import { api } from "@/lib/api";
import type { AnalyticsOverview, AuditLog, FunnelData, Lead, ReviewTask } from "@/lib/types";
import { formatPct, formatRelativeTime, formatUsd, humanize } from "@/lib/utils";

export default function OverviewPage() {
  const [overview, setOverview] = useState<AnalyticsOverview | null>(null);
  const [funnel, setFunnel] = useState<FunnelData | null>(null);
  const [leads, setLeads] = useState<Lead[]>([]);
  const [reviews, setReviews] = useState<ReviewTask[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLog[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([
      api.overview(),
      api.funnel(),
      api.listLeads({ limit: 7 }),
      api.listReviews("open"),
      api.auditLogs({ limit: 6 }),
    ])
      .then(([ov, fn, ls, rv, al]) => {
        setOverview(ov);
        setFunnel(fn);
        setLeads(ls.data);
        setReviews(rv.data);
        setAuditLogs(al.data);
      })
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  const tierChartData = overview
    ? [
        { name: "HOT", value: overview.tier_counts.hot || 0, color: "#B6F23A" },
        { name: "WARM", value: overview.tier_counts.warm || 0, color: "#D4A74A" },
        { name: "COLD", value: overview.tier_counts.cold || 0, color: "#737870" },
        { name: "UNSCORED", value: overview.tier_counts.unscored || 0, color: "#3F433E" },
      ]
    : [];

  const qualifiedCount = overview
    ? (overview.tier_counts.hot || 0) + (overview.tier_counts.warm || 0) + (overview.tier_counts.cold || 0)
    : 0;
  const qualRate =
    overview && overview.total_leads > 0 ? qualifiedCount / overview.total_leads : null;

  return (
    <div className="space-y-8">
      {/* Editorial Header with subtle halftone stipple */}
      <Reveal className="flex flex-wrap items-end justify-between gap-4 border-b border-border pb-6">
        <div>
          <Eyebrow>OPERATIONS / OVERVIEW</Eyebrow>
          <h1 className="mt-2 text-3xl font-medium tracking-[-0.03em] text-ink sm:text-[38px] sm:leading-[1.08]">
            Lead operations, at a glance.
          </h1>
          <p className="mt-2 max-w-xl text-sm leading-relaxed text-ink-muted">
            Live telemetry aggregated directly from persisted inbound events, qualification runs, routing decisions, and review queues.
          </p>
        </div>
        <div className="flex flex-col items-end gap-2">
          <StippleField className="hidden text-ink-subtle/70 sm:block" />
          {overview ? (
            <div className="flex flex-wrap items-center gap-2 font-mono text-[10px] uppercase tracking-wider">
              <span className="rounded-control border border-border-strong bg-card px-2.5 py-1 text-ink-muted">
                {overview.model_provider === "fake" ? "OFFLINE ADAPTER" : "LIVE GROQ"}
              </span>
              {overview.synthetic_leads > 0 ? (
                <span className="rounded-control border border-border bg-surface px-2.5 py-1 text-ink-subtle">
                  {overview.synthetic_leads} synthetic
                </span>
              ) : null}
            </div>
          ) : null}
        </div>
      </Reveal>

      {error ? <ErrorBanner message={error} /> : null}

      {loading ? (
        <div className="grid grid-cols-2 gap-px border border-border bg-border lg:grid-cols-5">
          {Array.from({ length: 5 }).map((_, i) => (
            <div key={i} className="h-[104px] animate-pulse bg-card" />
          ))}
        </div>
      ) : overview && overview.total_leads === 0 ? (
        <EmptyState
          icon={Inbox}
          title="No leads captured yet"
          description="Submit a lead through the Intake Simulator or send a signed Instagram webhook to populate scoring, funnel, and automation metrics."
          actionHref="/intake"
          actionLabel="Open Intake Simulator"
        />
      ) : overview ? (
        <>
          {/* Restrained hairline KPI strip with CountUp & subtle lime pulse on Hot Leads */}
          <Reveal delay={70}>
            <div className="grid grid-cols-2 gap-px border border-border bg-border lg:grid-cols-5">
              {[
                {
                  label: "TOTAL LEADS",
                  num: overview.total_leads,
                  suffix: "",
                  meta: `${overview.channel_counts.instagram || 0} IG · ${overview.channel_counts.web_form || 0} Web`,
                },
                {
                  label: "HOT LEADS",
                  num: overview.tier_counts.hot || 0,
                  suffix: "",
                  meta: "Meeting eligible",
                  accent: true,
                },
                {
                  label: "QUALIFICATION RATE",
                  num: qualRate !== null ? Math.round(qualRate * 100) : 0,
                  suffix: qualRate !== null ? "%" : "",
                  isNull: qualRate === null,
                  meta: `${qualifiedCount} of ${overview.total_leads} scored`,
                },
                {
                  label: "AWAITING REVIEW",
                  num: overview.open_review_tasks,
                  suffix: "",
                  meta: `${overview.dlq_count} DLQ · ${overview.opt_out_count} opted out`,
                },
                {
                  label: "MEETINGS BOOKED",
                  num: overview.meetings_confirmed,
                  suffix: "",
                  meta: `${overview.meetings_proposed} proposed`,
                },
              ].map((kpi) => (
                <div
                  key={kpi.label}
                  className={
                    kpi.accent
                      ? "bg-card px-5 py-4 ring-1 ring-inset ring-lime/40"
                      : "bg-card px-5 py-4"
                  }
                >
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-[10px] tracking-[0.12em] text-ink-subtle">
                      {kpi.label}
                    </span>
                    {kpi.accent ? (
                      <span className="h-1.5 w-1.5 rounded-full bg-lime animate-lime-pulse" />
                    ) : null}
                  </div>
                  <div className="mt-2 font-mono text-[28px] font-medium leading-none tracking-tight text-ink tabular-nums">
                    {kpi.isNull ? "—" : <CountUp value={kpi.num} suffix={kpi.suffix} />}
                  </div>
                  <div className="mt-2 font-mono text-[10px] text-ink-muted">{kpi.meta}</div>
                </div>
              ))}
            </div>
          </Reveal>

          {/* Embedded Deep Charcoal Spotlight Analytics Panel */}
          <Reveal delay={140}>
            <SpotlightPanel>
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-panel-border px-6 py-4">
              <div>
                <Eyebrow dark>TELEMETRY / QUALIFICATION & ROUTING</Eyebrow>
                <h2 className="mt-1 text-base font-medium tracking-tight text-panel-ink">
                  Distribution & funnel performance
                </h2>
              </div>
              <div className="flex flex-wrap items-center gap-4 font-mono text-[10px] uppercase tracking-wider text-panel-muted">
                <span className="flex items-center gap-1.5">
                  <span className="h-2 w-2 bg-lime" /> Hot / Active
                </span>
                <span className="flex items-center gap-1.5">
                  <span className="h-2 w-2 bg-[#D4A74A]" /> Warm
                </span>
                <span className="flex items-center gap-1.5">
                  <span className="h-2 w-2 bg-[#737870]" /> Cold
                </span>
              </div>
            </div>

            <div className="grid grid-cols-1 divide-y divide-panel-border lg:grid-cols-12 lg:divide-x lg:divide-y-0">
              {/* Distribution histogram */}
              <div className="p-6 lg:col-span-5">
                <div className="mb-4 flex items-center justify-between font-mono text-[10px] uppercase tracking-wider text-panel-muted">
                  <span>Tier Distribution</span>
                  <span className="tabular-nums">{overview.qualification_runs} runs</span>
                </div>
                <div className="h-[230px] w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={tierChartData} margin={{ top: 8, right: 8, left: -24, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="1 3" stroke="#2B2F2B" vertical={false} />
                      <XAxis
                        dataKey="name"
                        tick={{ fontSize: 10, fill: "#9A9E97", fontFamily: "JetBrains Mono, monospace" }}
                        axisLine={{ stroke: "#2B2F2B" }}
                        tickLine={false}
                      />
                      <YAxis
                        allowDecimals={false}
                        tick={{ fontSize: 10, fill: "#737870", fontFamily: "JetBrains Mono, monospace" }}
                        axisLine={false}
                        tickLine={false}
                      />
                      <Tooltip
                        cursor={{ fill: "rgba(241,240,236,0.04)" }}
                        contentStyle={{
                          backgroundColor: "#171917",
                          border: "1px solid #3A3F3A",
                          borderRadius: "3px",
                          fontSize: "11px",
                          fontFamily: "JetBrains Mono, monospace",
                          color: "#F1F0EC",
                        }}
                      />
                      <Bar dataKey="value" radius={[2, 2, 0, 0]} maxBarSize={42}>
                        {tierChartData.map((entry) => (
                          <Cell key={entry.name} fill={entry.color} />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>

              {/* Conversion funnel */}
              <div className="p-6 lg:col-span-7">
                <div className="mb-4 flex items-center justify-between font-mono text-[10px] uppercase tracking-wider text-panel-muted">
                  <span>Stage Conversion Funnel</span>
                  <span>Distinct Leads</span>
                </div>
                <div className="h-[230px] w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={funnel?.stages || []}
                      layout="vertical"
                      margin={{ top: 4, right: 20, left: 8, bottom: 0 }}
                    >
                      <CartesianGrid strokeDasharray="1 3" stroke="#2B2F2B" horizontal={false} />
                      <XAxis
                        type="number"
                        allowDecimals={false}
                        tick={{ fontSize: 10, fill: "#737870", fontFamily: "JetBrains Mono, monospace" }}
                        axisLine={{ stroke: "#2B2F2B" }}
                        tickLine={false}
                      />
                      <YAxis
                        type="category"
                        dataKey="stage"
                        width={118}
                        tick={{ fontSize: 10, fill: "#D4D3CE", fontFamily: "JetBrains Mono, monospace" }}
                        axisLine={false}
                        tickLine={false}
                      />
                      <Tooltip
                        cursor={{ fill: "rgba(241,240,236,0.04)" }}
                        contentStyle={{
                          backgroundColor: "#171917",
                          border: "1px solid #3A3F3A",
                          borderRadius: "3px",
                          fontSize: "11px",
                          fontFamily: "JetBrains Mono, monospace",
                          color: "#F1F0EC",
                        }}
                      />
                      <Bar dataKey="count" radius={[0, 2, 2, 0]} maxBarSize={18}>
                        {(funnel?.stages || []).map((entry) => (
                          <Cell
                            key={entry.stage}
                            fill={
                              entry.stage === "Hot Tier" || entry.stage === "Meeting Confirmed"
                                ? "#B6F23A"
                                : "#E6E4DC"
                            }
                          />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>

            {/* Technical telemetry footer bar */}
            <div className="grid grid-cols-2 divide-x divide-panel-border border-t border-panel-border bg-panel-elevated font-mono text-[11px] sm:grid-cols-4">
              <div className="px-5 py-3">
                <span className="text-[9px] uppercase tracking-wider text-panel-muted">Median Latency</span>
                <div className="mt-0.5 tabular-nums text-panel-ink">{overview.median_latency_ms} ms</div>
              </div>
              <div className="px-5 py-3">
                <span className="text-[9px] uppercase tracking-wider text-panel-muted">Avg Cost / Lead</span>
                <div className="mt-0.5 tabular-nums text-panel-ink">{formatUsd(overview.avg_cost_usd)}</div>
              </div>
              <div className="px-5 py-3">
                <span className="text-[9px] uppercase tracking-wider text-panel-muted">Follow-ups Sent</span>
                <div className="mt-0.5 tabular-nums text-panel-ink">{overview.sent_followups}</div>
              </div>
              <div className="px-5 py-3">
                <span className="text-[9px] uppercase tracking-wider text-panel-muted">Backend / Model</span>
                <div className="mt-0.5 truncate text-lime">{overview.storage_backend} · {overview.model_provider}</div>
              </div>
            </div>
            </SpotlightPanel>
          </Reveal>

          {/* Bottom Grid: Recent Leads + Attention Queue + Executions */}
          <Reveal delay={200}>
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            {/* Recent Leads */}
            <div className="rounded-panel border border-border bg-card lg:col-span-7">
              <div className="flex items-center justify-between border-b border-border px-5 py-3.5">
                <Eyebrow>RECENT LEAD ACTIVITY</Eyebrow>
                <Link
                  href="/leads"
                  className="group link-underline inline-flex items-center gap-1 font-mono text-[10px] uppercase tracking-wider text-ink-muted hover:text-ink"
                >
                  All leads <ArrowUpRight className="cta-arrow h-3 w-3" />
                </Link>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-border font-mono text-[10px] uppercase tracking-wider text-ink-subtle">
                      <th className="px-5 py-2.5 font-normal">Contact</th>
                      <th className="px-3 py-2.5 font-normal">Tier</th>
                      <th className="px-3 py-2.5 text-right font-normal">Score</th>
                      <th className="px-3 py-2.5 font-normal">Status</th>
                      <th className="px-5 py-2.5 text-right font-normal">Updated</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {leads.map((lead) => (
                      <tr key={lead.id} className="transition hover:bg-surface/50">
                        <td className="px-5 py-3">
                          <Link
                            href={`/leads/${lead.id}`}
                            className="font-medium text-ink hover:underline"
                          >
                            {lead.full_name || "Unnamed"}
                          </Link>
                          <div className="font-mono text-[10px] text-ink-subtle">
                            {lead.company_name || lead.primary_email || "—"}
                          </div>
                        </td>
                        <td className="px-3 py-3">
                          <TierBadge tier={lead.current_tier} />
                        </td>
                        <td className="px-3 py-3 text-right font-mono tabular-nums text-ink">
                          {lead.current_score ?? "—"}
                        </td>
                        <td className="px-3 py-3">
                          <StatusPill status={lead.status} />
                        </td>
                        <td className="px-5 py-3 text-right font-mono text-[10px] text-ink-subtle">
                          {formatRelativeTime(lead.updated_at)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            {/* Attention & Executions */}
            <div className="space-y-6 lg:col-span-5">
              <div className="rounded-panel border border-border bg-card">
                <div className="flex items-center justify-between border-b border-border px-5 py-3.5">
                  <span className="flex items-center gap-2 font-mono text-[10px] font-medium uppercase tracking-[0.14em] text-ink-subtle">
                    <ShieldAlert className="h-3.5 w-3.5 text-[#B5821A]" />
                    REQUIRES ATTENTION ({reviews.length})
                  </span>
                  <Link href="/reviews" className="font-mono text-[10px] uppercase tracking-wider text-ink-muted hover:text-ink">
                    Queue →
                  </Link>
                </div>
                <div className="divide-y divide-border">
                  {reviews.length === 0 ? (
                    <div className="px-5 py-8 text-center font-mono text-[11px] text-ink-subtle">
                      All leads cleared deterministic policy gates.
                    </div>
                  ) : (
                    reviews.slice(0, 4).map((task) => (
                      <Link
                        key={task.id}
                        href="/reviews"
                        className="flex items-center justify-between gap-3 px-5 py-3 transition hover:bg-surface/50"
                      >
                        <div className="min-w-0">
                          <div className="truncate text-xs font-medium text-ink">
                            {task.lead?.full_name || "Escalated Lead"}
                          </div>
                          <div className="font-mono text-[10px] text-ink-subtle">
                            {humanize(task.task_type)}
                          </div>
                        </div>
                        <StatusPill status={task.priority} />
                      </Link>
                    ))
                  )}
                </div>
              </div>

              <div className="rounded-panel border border-border bg-card">
                <div className="flex items-center justify-between border-b border-border px-5 py-3.5">
                  <Eyebrow>LATEST EXECUTIONS</Eyebrow>
                  <Link href="/audit" className="font-mono text-[10px] uppercase tracking-wider text-ink-muted hover:text-ink">
                    Log →
                  </Link>
                </div>
                <div className="divide-y divide-border">
                  {auditLogs.length === 0 ? (
                    <div className="px-5 py-6 text-center font-mono text-[11px] text-ink-subtle">
                      No audit events yet.
                    </div>
                  ) : (
                    auditLogs.slice(0, 5).map((a) => (
                      <div key={a.id} className="flex items-center justify-between gap-2 px-5 py-2.5 text-[11px]">
                        <span className="truncate font-mono text-ink">{a.action}</span>
                        <span className="shrink-0 font-mono text-[10px] text-ink-subtle">
                          {formatRelativeTime(a.created_at)}
                        </span>
                      </div>
                    ))
                  )}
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
