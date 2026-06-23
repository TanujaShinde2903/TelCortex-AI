"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  Sparkles, Users, UserMinus, DollarSign, ShieldCheck,
  Loader2, RefreshCw, Target, Lightbulb, AlertTriangle, Cpu, Zap,
  Mail, CheckCircle2,
} from "lucide-react";
import {
  BarChart, Bar, XAxis, YAxis, Tooltip,
  ResponsiveContainer, Cell,
} from "recharts";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useApi } from "@/hooks/useApi";
import { useOperatorContext } from "@/contexts/OperatorContext";
import { RISK_TIER_BG } from "@/lib/churn-types";
import type { ChurnIntelligenceResponse } from "@/lib/churn-types";
import type { PredictionsSummaryResponse, TopReason } from "@/lib/prediction-types";

function fmt(n: number, decimals = 0): string {
  return n.toLocaleString(undefined, {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });
}

// --------------------------------------------------------------------------- //
// KPI Card                                                             //
// --------------------------------------------------------------------------- //

interface KpiCardProps {
  label: string;
  value: string;
  sub?: string;
  icon: React.ElementType;
  color: string;
  loading: boolean;
}

function KpiCard({ label, value, sub, icon: Icon, color, loading }: KpiCardProps) {
  return (
    <div className="glass rounded-xl p-4 border border-white/10 flex flex-col gap-2 min-w-0">
      <div className="flex items-center justify-between">
        <span className="text-xs text-muted-foreground font-medium truncate">{label}</span>
        <div className={`p-1.5 rounded-lg bg-white/5 ${color}`}>
          <Icon className="h-3.5 w-3.5" />
        </div>
      </div>
      {loading ? (
        <Skeleton className="h-7 w-24" />
      ) : (
        <div>
          <span className={`text-2xl font-bold tabular-nums ${color}`}>{value}</span>
          {sub && <p className="text-xs text-muted-foreground mt-0.5">{sub}</p>}
        </div>
      )}
    </div>
  );
}

// --------------------------------------------------------------------------- //
// Distribution + drivers chart helpers                                //
// --------------------------------------------------------------------------- //

const TIER_COLOURS: Record<string, string> = {
  critical: "#f87171",
  high: "#fb923c",
  medium: "#facc15",
  low: "#34d399",
};

const DRIVER_COLOURS = ["#fb7185", "#f43f5e", "#e11d48", "#be123c", "#9f1239"];

function DistTooltip({ active, payload }: { active?: boolean; payload?: { payload: { tier: string; count: number } }[] }) {
  if (!active || !payload?.length) return null;
  const d = payload[0].payload;
  return (
    <div className="glass border border-white/10 rounded-lg px-3 py-2 text-xs shadow-xl">
      <p className="font-semibold text-foreground capitalize">{d.tier} risk</p>
      <p className="text-muted-foreground">{d.count} customers</p>
    </div>
  );
}

function DriversTooltip({ active, payload }: { active?: boolean; payload?: { payload: { label: string; impact_pct: number } }[] }) {
  if (!active || !payload?.length) return null;
  const d = payload[0].payload;
  return (
    <div className="glass border border-white/10 rounded-lg px-3 py-2 text-xs shadow-xl">
      <p className="font-semibold text-foreground mb-0.5">{d.label}</p>
      <p className="text-rose-400">{d.impact_pct}% of aggregate risk</p>
    </div>
  );
}

// --------------------------------------------------------------------------- //
// Main component                                                       //
// --------------------------------------------------------------------------- //

interface ChurnIntelligenceProps {
  refreshKey: number;
}

export default function ChurnIntelligence({ refreshKey }: ChurnIntelligenceProps) {
  const { operatorId } = useOperatorContext();
  const { data, loading, error, execute } = useApi<ChurnIntelligenceResponse>();
  const { data: predData, execute: execPred } = useApi<PredictionsSummaryResponse>();
  const pollRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const [generatingFor, setGeneratingFor] = useState<Set<string>>(new Set());
  const [generatedFor, setGeneratedFor] = useState<Set<string>>(new Set());

  const load = useCallback((refresh = false) => {
    return execute(
      `/api/churn/intelligence?operator_id=${operatorId}${refresh ? "&refresh=true" : ""}`
    );
  }, [operatorId, execute]);

  useEffect(() => { load(); }, [load, refreshKey]);
  useEffect(() => {
    execPred(`/api/predictions/summary?operator_id=${operatorId}`);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [operatorId, refreshKey]);

  const d = data;
  const ai = d?.ai;
  const isGenerating = ai?.status === "generating";

  // While the Ollama briefing is being generated in the background, poll for
  // the finished version. Stop once it's ready or the component unmounts.
  useEffect(() => {
    if (isGenerating) {
      pollRef.current = setTimeout(() => load(), 15000);
    }
    return () => {
      if (pollRef.current) clearTimeout(pollRef.current);
    };
  }, [isGenerating, load, refreshKey]);

  const distData = d
    ? (["critical", "high", "medium", "low"] as const).map(tier => ({
        tier,
        count: d.churn_distribution?.[tier] ?? 0,
      }))
    : [];

  const driverData = (d?.top_churn_drivers ?? []).map(item => ({
    label: item.label,
    impact_pct: item.impact_pct,
  }));

  const handleGenerateCampaign = async (subscriberId: string) => {
    setGeneratingFor(prev => new Set(prev).add(subscriberId));
    try {
      const res = await fetch(
        `/api/retention/campaigns/generate?operator_id=${operatorId}`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ subscriber_id: subscriberId }),
        }
      );
      if (res.ok) {
        setGeneratedFor(prev => new Set(prev).add(subscriberId));
      }
    } finally {
      setGeneratingFor(prev => { const s = new Set(prev); s.delete(subscriberId); return s; });
    }
  };

  const engine = ai?.engine ?? "";
  const isLLM = engine === "ollama";
  const engineLabel = isGenerating
    ? "Generating AI briefing..."
    : isLLM
      ? `Ollama${ai?.model ? ` - ${ai.model}` : ""}`
      : engine === "rule_based_fallback"
        ? "Rule-based (Ollama unavailable)"
        : engine === "none"
          ? "No data"
          : engine;

  return (
    <Card className="glass border-white/10">
      <CardHeader className="pb-3">
        <div className="flex items-center justify-between flex-wrap gap-2">
          <CardTitle className="text-sm font-semibold flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-rose-400" />
            AI Churn Intelligence
            <span className="text-xs font-normal text-muted-foreground">
              - Qwen3:8B retention briefing
            </span>
          </CardTitle>

          <div className="flex items-center gap-2">
            {engine && (
              <span
                className={`flex items-center gap-1.5 text-xs px-2.5 py-1 rounded-full border font-medium ${
                  isGenerating
                    ? "bg-amber-500/15 text-amber-400 border-amber-500/30"
                    : isLLM
                      ? "bg-rose-500/15 text-rose-400 border-rose-500/30"
                      : "bg-white/5 text-muted-foreground border-white/10"
                }`}
              >
                {isGenerating
                  ? <Loader2 className="h-3 w-3 animate-spin" />
                  : <Cpu className="h-3 w-3" />}
                {engineLabel}
              </span>
            )}
            <button
              onClick={() => load(true)}
              disabled={loading}
              className="p-1.5 rounded-lg text-muted-foreground hover:text-foreground hover:bg-white/5 transition-colors disabled:opacity-50"
              title="Regenerate AI briefing"
            >
              {loading
                ? <Loader2 className="h-3.5 w-3.5 animate-spin" />
                : <RefreshCw className="h-3.5 w-3.5" />
              }
            </button>
          </div>
        </div>
      </CardHeader>

      <CardContent className="space-y-5">
        {error && !loading && (
          <div className="flex items-center gap-2 text-xs text-amber-400 bg-amber-500/10 border border-amber-500/20 rounded-lg px-3 py-2">
            <AlertTriangle className="h-3.5 w-3.5 flex-shrink-0" />
            {error}
          </div>
        )}

        {/* ?? KPI row ??????????????????????????????????????????????? */}
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          <KpiCard
            label="Customers Analysed"
            value={loading ? "-" : fmt(d?.total_customers ?? 0)}
            sub="scored subscribers"
            icon={Users}
            color="text-teal-400"
            loading={loading}
          />
          <KpiCard
            label="Predicted Churners"
            value={loading ? "-" : fmt(d?.predicted_churners ?? 0)}
            sub="high or critical risk"
            icon={UserMinus}
            color="text-rose-400"
            loading={loading}
          />
          <KpiCard
            label="Revenue at Risk"
            value={loading ? "-" : (d?.revenue_at_risk_formatted ?? "-")}
            sub="monthly, high-risk cohort"
            icon={DollarSign}
            color="text-amber-400"
            loading={loading}
          />
          <KpiCard
            label="Est. Revenue Saved"
            value={loading ? "-" : (d?.estimated_revenue_saved_formatted ?? "-")}
            sub="with proactive retention"
            icon={ShieldCheck}
            color="text-emerald-400"
            loading={loading}
          />
        </div>

        {/* ?? AI executive summary ??????????????????????????????????? */}
        <div className="rounded-xl border border-rose-500/20 bg-gradient-to-br from-rose-500/[0.07] to-transparent p-4">
          <div className="flex items-center gap-2 mb-2">
            <Sparkles className="h-3.5 w-3.5 text-rose-400" />
            <span className="text-xs font-bold uppercase tracking-wider text-muted-foreground">
              AI Executive Summary
            </span>
          </div>
          {loading ? (
            <div className="space-y-2">
              <Skeleton className="h-4 w-full" />
              <Skeleton className="h-4 w-4/5" />
            </div>
          ) : (
            <p className="text-sm text-foreground/90 leading-relaxed">
              {ai?.executive_summary || "No summary available."}
            </p>
          )}
          {!loading && ai?.retention_strategy && (
            <p className="text-xs text-muted-foreground mt-3 pt-3 border-t border-white/5">
              <span className="font-semibold text-rose-400">Strategy: </span>
              {ai.retention_strategy}
            </p>
          )}
        </div>

        {/* ?? Reasons + Actions ?????????????????????????????????????? */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="glass rounded-xl border border-white/10 p-4">
            <div className="flex items-center gap-2 mb-3">
              <Target className="h-3.5 w-3.5 text-rose-400" />
              <span className="text-xs font-semibold text-foreground">Top Churn Reasons</span>
            </div>
            {loading ? (
              <div className="space-y-2">
                {[1, 2, 3].map(i => <Skeleton key={i} className="h-4 w-full" />)}
              </div>
            ) : (ai?.top_churn_reasons?.length ?? 0) === 0 ? (
              <p className="text-xs text-muted-foreground">No reasons identified yet.</p>
            ) : (
              <ul className="space-y-2">
                {ai!.top_churn_reasons.map((reason, i) => (
                  <li key={i} className="flex items-start gap-2 text-sm text-foreground/90">
                    <span className="mt-0.5 flex h-4 w-4 flex-shrink-0 items-center justify-center rounded-full bg-rose-500/15 text-[10px] font-bold text-rose-400">
                      {i + 1}
                    </span>
                    {reason}
                  </li>
                ))}
              </ul>
            )}
          </div>

          <div className="glass rounded-xl border border-white/10 p-4">
            <div className="flex items-center gap-2 mb-3">
              <Lightbulb className="h-3.5 w-3.5 text-emerald-400" />
              <span className="text-xs font-semibold text-foreground">Recommended Retention Actions</span>
            </div>
            {loading ? (
              <div className="space-y-2">
                {[1, 2, 3].map(i => <Skeleton key={i} className="h-4 w-full" />)}
              </div>
            ) : (ai?.recommended_actions?.length ?? 0) === 0 ? (
              <p className="text-xs text-muted-foreground">No actions recommended yet.</p>
            ) : (
              <ul className="space-y-2">
                {ai!.recommended_actions.map((action, i) => (
                  <li key={i} className="flex items-start gap-2 text-sm text-foreground/90">
                    <Lightbulb className="mt-0.5 h-3.5 w-3.5 flex-shrink-0 text-emerald-400" />
                    {action}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>

        {/* ?? Distribution + drivers charts ?????????????????????????? */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <div className="glass rounded-xl border border-white/10 p-4">
            <span className="text-xs font-semibold text-foreground">Churn Risk Distribution</span>
            {loading ? (
              <Skeleton className="h-[160px] w-full mt-3" />
            ) : (
              <ResponsiveContainer width="100%" height={170}>
                <BarChart data={distData} margin={{ top: 12, right: 8, left: -16, bottom: 0 }}>
                  <XAxis
                    dataKey="tier"
                    tick={{ fontSize: 11, fill: "var(--muted-foreground)" }}
                    axisLine={false}
                    tickLine={false}
                    tickFormatter={(v: string) => v.charAt(0).toUpperCase() + v.slice(1)}
                  />
                  <YAxis
                    tick={{ fontSize: 10, fill: "var(--muted-foreground)" }}
                    axisLine={false}
                    tickLine={false}
                    allowDecimals={false}
                  />
                  <Tooltip content={<DistTooltip />} cursor={{ fill: "rgba(255,255,255,0.04)" }} />
                  <Bar dataKey="count" radius={[4, 4, 0, 0]} maxBarSize={48}>
                    {distData.map((entry, idx) => (
                      <Cell key={idx} fill={TIER_COLOURS[entry.tier]} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>

          <div className="glass rounded-xl border border-white/10 p-4">
            <span className="text-xs font-semibold text-foreground">Top Churn Drivers</span>
            {loading ? (
              <Skeleton className="h-[160px] w-full mt-3" />
            ) : driverData.length === 0 ? (
              <p className="text-xs text-muted-foreground py-10 text-center">
                No driver data -  score subscribers first.
              </p>
            ) : (
              <ResponsiveContainer width="100%" height={Math.max(170, driverData.length * 34 + 16)}>
                <BarChart data={driverData} layout="vertical" margin={{ top: 8, right: 32, left: 0, bottom: 0 }}>
                  <XAxis
                    type="number"
                    domain={[0, 100]}
                    tick={{ fontSize: 10, fill: "var(--muted-foreground)" }}
                    tickFormatter={v => `${v}%`}
                    axisLine={false}
                    tickLine={false}
                  />
                  <YAxis
                    type="category"
                    dataKey="label"
                    width={150}
                    tick={{ fontSize: 10, fill: "var(--foreground)" }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <Tooltip content={<DriversTooltip />} cursor={{ fill: "rgba(255,255,255,0.04)" }} />
                  <Bar dataKey="impact_pct" radius={[0, 4, 4, 0]} maxBarSize={18}>
                    {driverData.map((_, idx) => (
                      <Cell key={idx} fill={DRIVER_COLOURS[idx % DRIVER_COLOURS.length]} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>

        {/* ?? Live SHAP Prediction Explanation ???????????????????????? */}
        {(() => {
          const churnPred = predData?.predictions?.churn;
          const reasons: TopReason[] = Array.isArray(churnPred?.details?.top_reasons)
            ? (churnPred!.details!.top_reasons as TopReason[])
            : [];
          const method = (churnPred?.details?.explanation as { method?: string } | undefined)?.method;
          const subscriberId = churnPred?.details?.subscriber_id as string | undefined;
          const isShap = method === "shap";
          const isFallback = method === "fallback";

          if (!churnPred || reasons.length === 0) return null;

          return (
            <div className="glass rounded-xl border border-white/10 p-4 space-y-3">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Zap className="h-3.5 w-3.5 text-violet-400" />
                  <span className="text-xs font-semibold text-foreground">
                    Live Prediction Explanation
                  </span>
                  <span className={`text-[9px] px-1.5 py-0.5 rounded border font-bold uppercase ${
                    isShap
                      ? "bg-violet-500/15 text-violet-300 border-violet-500/30"
                      : "bg-amber-500/15 text-amber-300 border-amber-500/30"
                  }`}>
                    {isShap ? "SHAP" : isFallback ? "Heuristic" : method ?? "-"}
                  </span>
                </div>
                {subscriberId && (
                  <span className="text-[9px] text-muted-foreground font-mono truncate max-w-[10rem]">
                    {subscriberId}
                  </span>
                )}
              </div>

              <div className="grid grid-cols-1 gap-1.5">
                {reasons.map((r, i) => (
                  <div key={i} className="flex items-center gap-3">
                    <span
                      className="text-[10px] text-foreground/75 truncate shrink-0"
                      style={{ width: "10rem" }}
                      title={r.feature}
                    >
                      {r.feature.replace(/_/g, " ")}
                    </span>
                    <div className="flex-1 h-1.5 rounded-full bg-white/10 overflow-hidden">
                      <div
                        className="h-full rounded-full bg-rose-400 transition-all duration-500"
                        style={{ width: `${r.impact}%` }}
                      />
                    </div>
                    <span className="text-[10px] tabular-nums font-semibold text-rose-400 w-9 text-right shrink-0">
                      {r.impact}%
                    </span>
                  </div>
                ))}
              </div>

              <p className="text-[9px] text-muted-foreground/60">
                Impact = normalised share of total SHAP magnitude (top {reasons.length} features)
                {isShap
                  ? " · XGBoost TreeExplainer"
                  : " · Heuristic fallback (SHAP unavailable)"}
              </p>
            </div>
          );
        })()}

        {/* ?? High-risk customer table ??????????????????????????????? */}
        <div>
          <div className="flex items-center justify-between gap-2 mb-3 flex-wrap">
            <div className="flex items-center gap-2">
              <UserMinus className="h-3.5 w-3.5 text-rose-400" />
              <span className="text-xs font-semibold text-foreground">High-Risk Customers</span>
              {!loading && d && (
                <span className="text-xs text-muted-foreground">
                  -  {d.high_risk_customers.length} shown
                </span>
              )}
            </div>
            {!loading && (d?.high_risk_customers?.length ?? 0) > 0 && (
              <Link
                href="/retention"
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-teal-500/15 text-teal-400 border border-teal-500/25 text-xs font-semibold hover:bg-teal-500/25 transition-colors"
              >
                <Mail className="h-3.5 w-3.5" />
                View All Campaigns
              </Link>
            )}
          </div>

          {loading ? (
            <div className="space-y-2">
              {[1, 2, 3, 4].map(i => <Skeleton key={i} className="h-9 w-full" />)}
            </div>
          ) : (d?.high_risk_customers?.length ?? 0) === 0 ? (
            <p className="text-xs text-muted-foreground py-6 text-center">
              No high-risk customers. Upload data and retrain the churn model to populate this table.
            </p>
          ) : (
            <div className="rounded-lg border border-white/10 overflow-hidden">
              <div className="grid grid-cols-[1.4fr_0.8fr_1fr_1.6fr_1.6fr_1.2fr] gap-3 px-4 py-2.5 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground border-b border-white/10 bg-white/[0.03]">
                <span>Customer ID</span>
                <span>Risk Score</span>
                <span>Churn Prob.</span>
                <span>Primary Reason</span>
                <span>Recommended Action</span>
                <span>Campaign</span>
              </div>
              <div className="divide-y divide-white/5 max-h-[420px] overflow-y-auto">
                {d!.high_risk_customers.map((c) => {
                  const isGenerating = generatingFor.has(c.customer_id);
                  const isDone = generatedFor.has(c.customer_id);
                  return (
                    <div
                      key={c.customer_id}
                      className="grid grid-cols-[1.4fr_0.8fr_1fr_1.6fr_1.6fr_1.2fr] gap-3 px-4 py-2.5 text-xs items-center hover:bg-white/5 transition-colors"
                    >
                      <span className="font-mono text-foreground truncate">{c.customer_id}</span>
                      <span>
                        <span
                          className={`inline-flex items-center px-2 py-0.5 rounded-md border text-[11px] font-semibold tabular-nums ${
                            RISK_TIER_BG[c.risk_tier] ?? "bg-white/5 border-white/10"
                          }`}
                        >
                          {c.risk_score}
                        </span>
                      </span>
                      <span className="tabular-nums text-foreground/80">
                        {(c.churn_probability * 100).toFixed(1)}%
                      </span>
                      <span className="text-foreground/80 truncate">{c.primary_reason}</span>
                      <span className="text-emerald-400/90 truncate">{c.recommended_action}</span>
                      <button
                        onClick={() => handleGenerateCampaign(c.customer_id)}
                        disabled={isGenerating || isDone}
                        className={`flex items-center gap-1 px-2 py-1 rounded-md text-[11px] font-medium transition-colors disabled:cursor-not-allowed ${
                          isDone
                            ? "text-emerald-400 bg-emerald-500/10"
                            : "text-teal-400 bg-teal-500/10 hover:bg-teal-500/20"
                        }`}
                        title={isDone ? "Campaign generated" : "Generate retention email"}
                      >
                        {isGenerating
                          ? <Loader2 className="h-3 w-3 animate-spin" />
                          : isDone
                            ? <CheckCircle2 className="h-3 w-3" />
                            : <Mail className="h-3 w-3" />}
                        {isDone ? "Generated" : isGenerating ? "..." : "Campaign"}
                      </button>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      </CardContent>
    </Card>
  );
}
