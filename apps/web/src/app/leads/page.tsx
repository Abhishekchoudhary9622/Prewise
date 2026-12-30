"use client";

import { Search, Users } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { EmptyState, ErrorBanner } from "@/components/shared/EmptyState";
import { Eyebrow, StatusPill, TierBadge } from "@/components/shared/StatusBadge";
import { api } from "@/lib/api";
import type { Lead } from "@/lib/types";
import { cn, formatPct, formatRelativeTime, humanize } from "@/lib/utils";

const TIER_TABS = [
  { key: "", label: "All" },
  { key: "hot", label: "Hot" },
  { key: "warm", label: "Warm" },
  { key: "cold", label: "Cold" },
  { key: "unscored", label: "Unscored" },
];

export default function LeadsPage() {
  const [leads, setLeads] = useState<Lead[]>([]);
  const [total, setTotal] = useState(0);
  const [tier, setTier] = useState("");
  const [channel, setChannel] = useState("");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);
    const t = setTimeout(() => {
      api
        .listLeads({
          tier: tier || undefined,
          channel: channel || undefined,
          search: search.trim() || undefined,
          limit: 100,
        })
        .then((res) => {
          setLeads(res.data);
          setTotal(res.total);
          setError(null);
        })
        .catch((err: Error) => setError(err.message))
        .finally(() => setLoading(false));
    }, 150);
    return () => clearTimeout(t);
  }, [tier, channel, search]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-border pb-6">
        <div>
          <Eyebrow>OPERATIONS / LEADS</Eyebrow>
          <h1 className="mt-2 text-3xl font-medium tracking-[-0.03em] text-ink">
            Leads
          </h1>
          <p className="mt-1.5 text-sm text-ink-muted">
            Canonical records deduplicated across Instagram webhooks and website forms.
          </p>
        </div>
        <span className="font-mono text-[11px] uppercase tracking-wider text-ink-subtle tabular-nums">
          {total} records
        </span>
      </div>

      {/* Filter bar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center border border-border bg-card">
          {TIER_TABS.map((tab) => (
            <button
              key={tab.key}
              type="button"
              onClick={() => setTier(tab.key)}
              className={cn(
                "border-r border-border px-3.5 py-2 font-mono text-[10px] uppercase tracking-wider transition last:border-r-0",
                tier === tab.key
                  ? "bg-[#171917] text-lime dark:bg-lime dark:text-[#171917]"
                  : "text-ink-muted hover:bg-surface hover:text-ink"
              )}
            >
              {tab.label}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Filter by source channel"
            value={channel}
            onChange={(e) => setChannel(e.target.value)}
            className="h-9 rounded-control border border-border-strong bg-card px-3 font-mono text-[11px] text-ink outline-none"
          >
            <option value="">All sources</option>
            <option value="instagram">Instagram</option>
            <option value="web_form">Web Form</option>
          </select>

          <div className="flex h-9 items-center gap-2 rounded-control border border-border-strong bg-card px-3">
            <Search className="h-3.5 w-3.5 text-ink-subtle" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search name, email, company..."
              className="w-52 bg-transparent text-xs text-ink outline-none placeholder:text-ink-subtle"
            />
          </div>
        </div>
      </div>

      {error ? <ErrorBanner message={error} /> : null}

      {loading ? (
        <div className="h-72 animate-pulse rounded-panel border border-border bg-card" />
      ) : leads.length === 0 ? (
        <EmptyState
          icon={Users}
          title="No matching leads"
          description="Adjust your search or tier filter, or ingest a new lead using the Intake Simulator."
          actionHref="/intake"
          actionLabel="Open Intake Simulator"
        />
      ) : (
        <div className="overflow-hidden rounded-panel border border-border bg-card">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-border bg-surface/60 font-mono text-[10px] uppercase tracking-wider text-ink-subtle">
                  <th className="px-4 py-3 font-normal">ID</th>
                  <th className="px-3 py-3 font-normal">Contact & Company</th>
                  <th className="px-3 py-3 font-normal">Source</th>
                  <th className="px-3 py-3 font-normal">Score</th>
                  <th className="px-3 py-3 font-normal">Tier</th>
                  <th className="px-3 py-3 font-normal">Status</th>
                  <th className="px-4 py-3 text-right font-normal">Updated</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {leads.map((lead) => (
                  <tr key={lead.id} className="transition hover:bg-surface/50">
                    <td className="px-4 py-3 font-mono text-[10px] text-ink-subtle tabular-nums">
                      {lead.id.slice(0, 8)}
                    </td>
                    <td className="px-3 py-3">
                      <div className="flex flex-wrap items-center gap-2">
                        <Link
                          href={`/leads/${lead.id}`}
                          className="font-medium text-ink hover:underline"
                        >
                          {lead.full_name || "Unnamed Lead"}
                        </Link>
                        {lead.opt_out ? (
                          <span className="rounded-control border border-red-300 bg-red-50 px-1.5 py-0.5 font-mono text-[9px] uppercase text-red-800 dark:border-red-900 dark:bg-red-950/50 dark:text-red-300">
                            opt-out
                          </span>
                        ) : null}
                        {lead.is_synthetic ? (
                          <span className="rounded-control border border-border bg-surface px-1 py-0.5 font-mono text-[9px] uppercase text-ink-subtle">
                            syn
                          </span>
                        ) : null}
                      </div>
                      <div className="mt-0.5 text-[11px] text-ink-subtle">
                        {lead.company_name ? `${lead.company_name} · ` : ""}
                        {lead.primary_email || lead.primary_phone || "—"}
                      </div>
                    </td>
                    <td className="px-3 py-3 font-mono text-[10px] uppercase tracking-wide text-ink-muted">
                      {humanize(lead.source_channel)}
                    </td>
                    <td className="px-3 py-3">
                      <div className="flex items-center gap-2.5">
                        <span className="w-7 font-mono text-xs font-medium tabular-nums text-ink">
                          {lead.current_score ?? "—"}
                        </span>
                        <div className="h-1 w-14 bg-surface">
                          <div
                            className={cn(
                              "h-full",
                              lead.current_tier === "hot"
                                ? "bg-lime"
                                : lead.current_tier === "warm"
                                  ? "bg-[#B5821A]"
                                  : "bg-ink-subtle"
                            )}
                            style={{ width: `${Math.min(100, lead.current_score ?? 0)}%` }}
                          />
                        </div>
                        <span className="hidden font-mono text-[10px] text-ink-subtle sm:inline tabular-nums">
                          {formatPct(lead.current_confidence)}
                        </span>
                      </div>
                    </td>
                    <td className="px-3 py-3">
                      <TierBadge tier={lead.current_tier} />
                    </td>
                    <td className="px-3 py-3">
                      <StatusPill status={lead.status} />
                    </td>
                    <td className="px-4 py-3 text-right font-mono text-[10px] text-ink-subtle">
                      {formatRelativeTime(lead.updated_at)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
