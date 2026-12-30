"use client";

import { BarChart3 } from "lucide-react";
import { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { CountUp } from "@/components/motion/CountUp";
import { Reveal } from "@/components/motion/Reveal";
import { SpotlightPanel } from "@/components/motion/SpotlightPanel";
import { EmptyState, ErrorBanner } from "@/components/shared/EmptyState";
import { Eyebrow, StatusPill, TierBadge } from "@/components/shared/StatusBadge";
import { api } from "@/lib/api";
import type { EvalRun } from "@/lib/types";
import { cn, formatPct, formatUsd } from "@/lib/utils";

export default function EvaluationsPage() {
  const [runs, setRuns] = useState<EvalRun[]>([]);
  const [comparison, setComparison] = useState<{
    baseline: EvalRun;
    candidate: EvalRun;
    deltas: Record<string, number>;
  } | null>(null);
  const [selectedRunDetail, setSelectedRunDetail] = useState<EvalRun | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .evalRuns()
      .then(async (res) => {
        setRuns(res.data);
        if (res.data.length >= 2) {
          const [cmp, full] = await Promise.all([
            api.compareEvals(res.data[1].id, res.data[0].id),
            api.evalRun(res.data[0].id),
          ]);
          setComparison(cmp);
          setSelectedRunDetail(full);
        } else if (res.data.length === 1) {
          const full = await api.evalRun(res.data[0].id);
          setSelectedRunDetail(full);
        }
      })
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  const primary = comparison?.candidate || runs[0];
  const isOffline = primary?.model_provider === "fake";

  const chartData = comparison
    ? [
        {
          metric: "ACCURACY",
          baseline: Math.round(comparison.baseline.summary_metrics.accuracy * 100),
          candidate: Math.round(comparison.candidate.summary_metrics.accuracy * 100),
        },
        {
          metric: "MACRO F1",
          baseline: Math.round(comparison.baseline.summary_metrics.macro_f1 * 100),
          candidate: Math.round(comparison.candidate.summary_metrics.macro_f1 * 100),
        },
        {
          metric: "HOT RECALL",
          baseline: Math.round(comparison.baseline.summary_metrics.hot_recall * 100),
          candidate: Math.round(comparison.candidate.summary_metrics.hot_recall * 100),
        },
        {
          metric: "EXTRACTION",
          baseline: Math.round(comparison.baseline.summary_metrics.extraction_accuracy * 100),
          candidate: Math.round(comparison.candidate.summary_metrics.extraction_accuracy * 100),
        },
        {
          metric: "ROUTING",
          baseline: Math.round(comparison.baseline.summary_metrics.routing_correctness * 100),
          candidate: Math.round(comparison.candidate.summary_metrics.routing_correctness * 100),
        },
        {
          metric: "SAFETY",
          baseline: Math.round(comparison.baseline.summary_metrics.safety_pass_rate * 100),
          candidate: Math.round(comparison.candidate.summary_metrics.safety_pass_rate * 100),
        },
      ]
    : [];

  return (
    <div className="space-y-7">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-border pb-6">
        <div>
          <Eyebrow>OBSERVABILITY / EVALUATIONS</Eyebrow>
          <h1 className="mt-2 text-3xl font-medium tracking-[-0.03em] text-ink">
            Evaluation Benchmarks
          </h1>
          <p className="mt-1.5 text-sm text-ink-muted">
            Controlled prompt and rubric comparisons persisted from real harness executions.
          </p>
        </div>
        {primary ? (
          <span
            className={cn(
              "rounded-control border px-2.5 py-1 font-mono text-[10px] font-medium uppercase tracking-wider",
              isOffline
                ? "border-[#C9B382] bg-[#F5EEDC] text-[#6B4A08] dark:border-[#6B5423] dark:bg-[#272011] dark:text-[#E8C87A]"
                : "border-ink/20 bg-lime text-lime-ink"
            )}
          >
            {isOffline ? "OFFLINE · FAKE ADAPTER" : "LIVE · GROQ INFERENCE"}
          </span>
        ) : null}
      </div>

      {error ? <ErrorBanner message={error} /> : null}

      {loading ? (
        <div className="h-80 animate-pulse rounded-panel border border-border bg-card" />
      ) : runs.length === 0 ? (
        <EmptyState
          icon={BarChart3}
          title="No persisted evaluation runs"
          description="Run the evaluation CLI (offline or with --require-live and GROQ_API_KEY) to load real benchmark metrics, confusion matrices, and case-level results."
        />
      ) : (
        <>
          {/* Signature Dark Analytics Hero */}
          <Reveal delay={60}>
          <SpotlightPanel>
            <div className="grid grid-cols-2 divide-x divide-y divide-panel-border border-b border-panel-border sm:grid-cols-3 lg:grid-cols-6 lg:divide-y-0">
              {primary
                ? [
                    { label: "TIER ACCURACY", val: Math.round(primary.summary_metrics.accuracy * 100) },
                    { label: "MACRO F1", val: Math.round(primary.summary_metrics.macro_f1 * 100) },
                    { label: "HOT RECALL", val: Math.round(primary.summary_metrics.hot_recall * 100), lime: true },
                    { label: "EXTRACTION", val: Math.round(primary.summary_metrics.extraction_accuracy * 100) },
                    { label: "ROUTING", val: Math.round(primary.summary_metrics.routing_correctness * 100) },
                    { label: "SAFETY", val: Math.round(primary.summary_metrics.safety_pass_rate * 100) },
                  ].map((m) => (
                    <div key={m.label} className="px-5 py-4">
                      <div className="font-mono text-[9px] uppercase tracking-[0.14em] text-panel-muted">
                        {m.label}
                      </div>
                      <div
                        className={cn(
                          "mt-1.5 font-mono text-2xl font-medium tabular-nums",
                          m.lime ? "text-lime" : "text-panel-ink"
                        )}
                      >
                        <CountUp value={m.val} suffix="%" />
                      </div>
                    </div>
                  ))
                : null}
            </div>

            {comparison ? (
              <div className="grid grid-cols-1 divide-y divide-panel-border lg:grid-cols-12 lg:divide-x lg:divide-y-0">
                {/* Technical Histogram */}
                <div className="p-6 lg:col-span-7">
                  <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
                    <Eyebrow dark>
                      {`${comparison.baseline.rubric_version} VS ${comparison.candidate.rubric_version}`}
                    </Eyebrow>
                    <span className="font-mono text-[10px] text-panel-muted">
                      {primary?.total_cases} cases · {primary?.model_name}
                    </span>
                  </div>
                  <div className="h-[260px] w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={chartData} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
                        <CartesianGrid strokeDasharray="1 3" stroke="#2B2F2B" vertical={false} />
                        <XAxis
                          dataKey="metric"
                          tick={{ fontSize: 10, fill: "#9A9E97", fontFamily: "JetBrains Mono, monospace" }}
                          axisLine={{ stroke: "#2B2F2B" }}
                          tickLine={false}
                        />
                        <YAxis
                          domain={[0, 100]}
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
                        <Legend wrapperStyle={{ fontSize: "10px", fontFamily: "JetBrains Mono, monospace" }} />
                        <Bar
                          dataKey="baseline"
                          name={`${comparison.baseline.prompt_version}/${comparison.baseline.rubric_version}`}
                          fill="#5B6059"
                          radius={[2, 2, 0, 0]}
                        />
                        <Bar
                          dataKey="candidate"
                          name={`${comparison.candidate.prompt_version}/${comparison.candidate.rubric_version}`}
                          fill="#B6F23A"
                          radius={[2, 2, 0, 0]}
                        />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </div>

                {/* Confusion Matrix */}
                <div className="p-6 lg:col-span-5">
                  <Eyebrow dark>CONFUSION MATRIX (N = 40 SCORED)</Eyebrow>
                  <p className="mt-1 mb-4 font-mono text-[10px] text-panel-muted">
                    Actual tier (rows) × Predicted tier (cols) · 6 safety cases excluded
                  </p>
                  <table className="w-full border-collapse text-center font-mono text-xs">
                    <thead>
                      <tr className="text-[10px] uppercase tracking-wider text-panel-muted">
                        <th className="p-2 text-left font-normal">Actual \ Pred</th>
                        <th className="p-2 font-normal">Hot</th>
                        <th className="p-2 font-normal">Warm</th>
                        <th className="p-2 font-normal">Cold</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(["hot", "warm", "cold"] as const).map((actual, rIdx) => (
                        <tr key={actual}>
                          <td className="border border-panel-border bg-panel-elevated p-2.5 text-left text-[10px] uppercase tracking-wider text-panel-muted">
                            {actual}
                          </td>
                          {(["hot", "warm", "cold"] as const).map((pred, cIdx) => {
                            const val = comparison.candidate.confusion_matrix[actual]?.[pred] ?? 0;
                            const diag = actual === pred;
                            return (
                              <td
                                key={pred}
                                style={{ animationDelay: `${(rIdx * 3 + cIdx) * 45}ms` }}
                                className={cn(
                                  "animate-matrix-cell border border-panel-border p-3.5 text-base font-medium tabular-nums transition-transform hover:scale-[1.03]",
                                  diag && val > 0
                                    ? "bg-lime/20 text-lime"
                                    : val > 0
                                      ? "bg-[#3A2F18] text-[#E8C87A]"
                                      : "text-panel-muted/40"
                                )}
                              >
                                {val}
                              </td>
                            );
                          })}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            ) : null}
          </SpotlightPanel>
          </Reveal>

          {/* Benchmark Run Ledger */}
          <Reveal delay={130}>
          <div className="overflow-hidden rounded-panel border border-border bg-card">
            <div className="border-b border-border bg-surface/60 px-5 py-3">
              <Eyebrow>BENCHMARK RUN LEDGER</Eyebrow>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-border font-mono text-[10px] uppercase tracking-wider text-ink-subtle">
                    <th className="px-5 py-2.5 font-normal">Run</th>
                    <th className="px-3 py-2.5 font-normal">Mode</th>
                    <th className="px-3 py-2.5 font-normal">Prompt / Rubric</th>
                    <th className="px-3 py-2.5 text-right font-normal">Hot P/R</th>
                    <th className="px-3 py-2.5 text-right font-normal">Macro F1</th>
                    <th className="px-3 py-2.5 text-right font-normal">Routing</th>
                    <th className="px-3 py-2.5 text-right font-normal">P95 Lat</th>
                    <th className="px-5 py-2.5 text-right font-normal">Cost / Lead</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border font-mono text-[11px] tabular-nums">
                  {runs.map((r) => (
                    <tr key={r.id} className="hover:bg-surface/40">
                      <td className="px-5 py-3 font-sans font-medium text-ink">{r.name}</td>
                      <td className="px-3 py-3 text-[10px] uppercase text-ink-muted">{r.model_provider}</td>
                      <td className="px-3 py-3 text-ink-muted">
                        {r.prompt_version} / {r.rubric_version}
                      </td>
                      <td className="px-3 py-3 text-right">
                        {formatPct(r.summary_metrics.per_class?.hot?.precision)} / {formatPct(r.summary_metrics.hot_recall)}
                      </td>
                      <td className="px-3 py-3 text-right">{formatPct(r.summary_metrics.macro_f1)}</td>
                      <td className="px-3 py-3 text-right">{formatPct(r.summary_metrics.routing_correctness)}</td>
                      <td className="px-3 py-3 text-right">{r.p95_latency_ms}ms</td>
                      <td className="px-5 py-3 text-right">{formatUsd(r.avg_cost_usd)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
          </Reveal>

          {/* Case-Level Results Table */}
          {selectedRunDetail?.case_results?.length ? (
            <Reveal delay={180}>
            <div className="overflow-hidden rounded-panel border border-border bg-card">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border bg-surface/60 px-5 py-3">
                <Eyebrow>{`CASE-LEVEL RESULTS / ${selectedRunDetail.name}`}</Eyebrow>
                <span className="font-mono text-[10px] text-ink-subtle">
                  {selectedRunDetail.case_results.length} cases
                </span>
              </div>
              <div className="max-h-[420px] overflow-auto">
                <table className="w-full text-left text-xs">
                  <thead className="sticky top-0 bg-card">
                    <tr className="border-b border-border font-mono text-[10px] uppercase tracking-wider text-ink-subtle">
                      <th className="px-5 py-2.5 font-normal">Case</th>
                      <th className="px-3 py-2.5 font-normal">Expected → Pred Tier</th>
                      <th className="px-3 py-2.5 font-normal">Route Check</th>
                      <th className="px-3 py-2.5 text-right font-normal">Score</th>
                      <th className="px-3 py-2.5 text-right font-normal">Conf.</th>
                      <th className="px-5 py-2.5 text-right font-normal">Result</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border font-mono text-[11px]">
                    {selectedRunDetail.case_results.map((c) => {
                      const ok = c.tier_correct && c.route_correct;
                      return (
                        <tr key={c.case_id} className={cn("hover:bg-surface/40", !ok && "bg-[#F5EEDC]/40 dark:bg-[#272011]/40")}>
                          <td className="px-5 py-2.5 font-medium text-ink">{c.case_id}</td>
                          <td className="px-3 py-2.5">
                            <span className="inline-flex items-center gap-1.5">
                              <TierBadge tier={c.expected_tier} />
                              <span className="text-ink-subtle">→</span>
                              <TierBadge tier={c.predicted_tier} />
                            </span>
                          </td>
                          <td className="px-3 py-2.5">
                            <StatusPill status={c.predicted_route} />
                          </td>
                          <td className="px-3 py-2.5 text-right tabular-nums text-ink">
                            {c.predicted_score ?? "—"}
                          </td>
                          <td className="px-3 py-2.5 text-right tabular-nums text-ink-muted">
                            {formatPct(c.predicted_confidence)}
                          </td>
                          <td className="px-5 py-2.5 text-right">
                            <span
                              className={cn(
                                "rounded-control border px-1.5 py-0.5 text-[9px] uppercase",
                                ok
                                  ? "border-ink/20 bg-lime/25 text-ink dark:border-lime/30 dark:text-lime"
                                  : "border-[#C9B382] bg-[#F5EEDC] text-[#6B4A08] dark:border-[#6B5423] dark:text-[#E8C87A]"
                              )}
                            >
                              {ok ? "pass" : "delta"}
                            </span>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
            </Reveal>
          ) : null}
        </>
      )}
    </div>
  );
}
