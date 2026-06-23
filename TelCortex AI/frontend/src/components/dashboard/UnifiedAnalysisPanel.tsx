"use client";

import { useState, useCallback, useEffect } from "react";
import {
  Brain,
  RefreshCw,
  ShieldAlert,
  IndianRupee,
  WifiOff,
  Users,
  Signal,
  Lightbulb,
  GitBranch,
  CheckCircle2,
  AlertTriangle,
  ChevronDown,
  ChevronUp,
  Zap,
  Cpu,
} from "lucide-react";
import { apiFetch } from "@/lib/utils";
import type {
  UnifiedAnalysisResponse,
  RecommendedAction,
} from "@/lib/unified-analysis-types";

function formatInr(value: number): string {
  if (!value) return "0";
  if (value >= 10_000_000) return `${(value / 10_000_000).toFixed(1)}Cr`;
  if (value >= 100_000) return `${(value / 100_000).toFixed(1)}L`;
  if (value >= 1_000) return `${(value / 1_000).toFixed(1)}K`;
  return `${Math.round(value).toLocaleString("en-IN")}`;
}

function confidenceColor(score: number): string {
  if (score >= 0.8) return "text-emerald-400";
  if (score >= 0.6) return "text-amber-400";
  return "text-red-400";
}

function priorityBadge(priority: string) {
  const map: Record<string, string> = {
    critical: "bg-red-500/20 text-red-400 border-red-500/40",
    high: "bg-orange-500/20 text-orange-400 border-orange-500/40",
    medium: "bg-amber-500/20 text-amber-400 border-amber-500/40",
    low: "bg-emerald-500/20 text-emerald-400 border-emerald-500/40",
  };
  return map[priority] ?? map.medium;
}

const AGENT_LABELS: Record<string, string> = {
  fraud_detection: "Fraud",
  revenue_leakage: "Leakage",
  network_anomaly: "Network",
  qos_monitor: "QoS",
  churn_prediction: "Churn",
  customer_experience: "CX",
};

function KpiCard({
  icon: Icon,
  label,
  value,
  sub,
  color,
  border,
  bg,
}: {
  icon: React.ElementType;
  label: string;
  value: string;
  sub?: string;
  color: string;
  border: string;
  bg: string;
}) {
  return (
    <div className={`rounded-lg border ${border} bg-gradient-to-br ${bg} p-3 flex items-start gap-2.5`}>
      <div className={`mt-0.5 shrink-0 ${color}`}>
        <Icon className="h-4 w-4" />
      </div>
      <div className="min-w-0">
        <p className={`text-base font-bold ${color}`}>{value}</p>
        <p className="text-[10px] font-semibold text-foreground leading-tight">{label}</p>
        {sub && <p className="text-[9px] text-muted-foreground leading-tight">{sub}</p>}
      </div>
    </div>
  );
}

function ActionRow({ action }: { action: RecommendedAction }) {
  const priorityMap: Record<number, string> = {
    1: "bg-red-500/25 text-red-400",
    2: "bg-orange-500/25 text-orange-400",
    3: "bg-amber-500/25 text-amber-400",
  };
  const badge = priorityMap[action.priority] ?? "bg-blue-500/25 text-blue-400";
  return (
    <div className="flex items-start gap-2 py-1.5 border-b border-border/20 last:border-0">
      <span className={`mt-0.5 shrink-0 rounded px-1 py-0.5 text-[9px] font-bold ${badge}`}>
        P{action.priority}
      </span>
      <div className="min-w-0 flex-1">
        <p className="text-[11px] text-foreground leading-tight">{action.action}</p>
        <p className="text-[9px] text-muted-foreground">
          {action.owner} &middot; {action.timeline}
        </p>
      </div>
    </div>
  );
}

export default function UnifiedAnalysisPanel({
  batchId,
  refreshKey,
}: {
  batchId?: string;
  refreshKey?: number;
}) {
  const [data, setData] = useState<UnifiedAnalysisResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [rootCausesOpen, setRootCausesOpen] = useState(false);
  const [actionsOpen, setActionsOpen] = useState(true);
  const [execActionsOpen, setExecActionsOpen] = useState(false);
  const [llmHealth, setLlmHealth] = useState<{
    provider: string;
    model: string;
    status: string;
    latency_ms: number;
  } | null>(null);

  useEffect(() => {
    apiFetch<{ provider: string; model: string; status: string; latency_ms: number }>(
      "/api/llm/health"
    )
      .then((h) => setLlmHealth(h))
      .catch(() => setLlmHealth({ provider: "ollama", model: "qwen3:8b", status: "unavailable", latency_ms: 0 }));
  }, []);

  // refreshKey in deps keeps linter happy even if unused directly
  const runAnalysis = useCallback(
    async (demo = false) => {
      setLoading(true);
      setError(null);
      try {
        const body: Record<string, unknown> = {};
        if (batchId) body.batch_id = batchId;
        if (demo) body.trigger_demo = true;

        const res = await apiFetch<UnifiedAnalysisResponse>("/api/unified-analysis", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        });
        if (res.status === "ok" && res.data) {
          setData(res.data);
        } else {
          setError(res.message ?? "Analysis failed");
        }
      } catch (e: unknown) {
        setError(e instanceof Error ? e.message : "Network error");
      } finally {
        setLoading(false);
      }
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [batchId, refreshKey]
  );

  const summary = data?.analytics_summary;
  const decision = data?.executive_decision;
  const outcomes = data?.business_outcomes;

  return (
    <div className="glass rounded-xl border border-border/35 bg-card/20 p-4 space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between flex-wrap gap-2">
        <div className="flex items-center gap-2">
          <Brain className="h-4 w-4 text-violet-400" />
          <p className="text-[11px] font-bold uppercase tracking-wider text-muted-foreground">
            AI Decision Engine &middot; Unified Analysis
          </p>
          {decision?.priority && (
            <span
              className={`rounded border px-1.5 py-0.5 text-[9px] font-bold uppercase ${priorityBadge(decision.priority)}`}
            >
              {decision.priority}
            </span>
          )}
        </div>
        <div className="flex items-center gap-2">
          {loading && <RefreshCw className="h-3.5 w-3.5 text-muted-foreground animate-spin" />}
          {decision?.ai_confidence_score !== undefined && (
            <span className={`text-[10px] font-semibold ${confidenceColor(decision.ai_confidence_score)}`}>
              {Math.round(decision.ai_confidence_score * 100)}% confidence
            </span>
          )}
          <button
            onClick={() => runAnalysis(false)}
            disabled={loading}
            className="flex items-center gap-1 rounded-lg bg-violet-500/20 border border-violet-500/40 px-2.5 py-1 text-[10px] font-semibold text-violet-300 hover:bg-violet-500/30 transition-colors disabled:opacity-50"
          >
            <Zap className="h-3 w-3" />
            Run Analysis
          </button>
          <button
            onClick={() => runAnalysis(true)}
            disabled={loading}
            className="flex items-center gap-1 rounded-lg bg-card/40 border border-border/40 px-2.5 py-1 text-[10px] font-semibold text-muted-foreground hover:text-foreground transition-colors disabled:opacity-50"
          >
            Demo
          </button>
        </div>
      </div>

      {/* Empty state */}
      {!data && !loading && (
        <div className="text-center py-8 space-y-2">
          <Brain className="h-8 w-8 text-muted-foreground/40 mx-auto" />
          <p className="text-[11px] text-muted-foreground">
            Click{" "}
            <span className="text-violet-400 font-semibold">Run Analysis</span>{" "}
            to generate an executive decision report from the latest batch, or{" "}
            <span
              className="text-muted-foreground/70 hover:text-foreground cursor-pointer underline underline-offset-2"
              onClick={() => runAnalysis(true)}
            >
              try Demo mode
            </span>{" "}
            for a preview.
          </p>
        </div>
      )}

      {/* Error state */}
      {error && (
        <div className="rounded-lg border border-red-500/30 bg-red-500/10 p-3 flex items-center gap-2">
          <AlertTriangle className="h-4 w-4 text-red-400 shrink-0" />
          <p className="text-[11px] text-red-300">{error}</p>
        </div>
      )}

      {data && (
        <>
          {/* KPI Cards - 6 widgets */}
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2">
            <KpiCard
              icon={Signal}
              label="CDRs Processed"
              value={(summary?.total_cdrs_processed ?? 0).toLocaleString()}
              sub="this batch"
              color="text-sky-400"
              border="border-sky-500/30"
              bg="from-sky-500/15 to-sky-500/5"
            />
            <KpiCard
              icon={IndianRupee}
              label="Revenue at Risk"
              value={formatInr(summary?.estimated_revenue_at_risk ?? 0)}
              sub="fraud + leakage"
              color="text-amber-400"
              border="border-amber-500/30"
              bg="from-amber-500/15 to-amber-500/5"
            />
            <KpiCard
              icon={ShieldAlert}
              label="Fraud Cases"
              value={String(summary?.fraud_cases ?? 0)}
              sub="flagged CDRs"
              color="text-red-400"
              border="border-red-500/30"
              bg="from-red-500/15 to-red-500/5"
            />
            <KpiCard
              icon={WifiOff}
              label="QoS Incidents"
              value={String(summary?.qos_violations ?? 0)}
              sub="SLA violations"
              color="text-orange-400"
              border="border-orange-500/30"
              bg="from-orange-500/15 to-orange-500/5"
            />
            <KpiCard
              icon={Users}
              label="Customer Impact"
              value={String(summary?.affected_customers ?? 0)}
              sub={`${summary?.churn_risk_high_count ?? 0} high churn risk`}
              color="text-purple-400"
              border="border-purple-500/30"
              bg="from-purple-500/15 to-purple-500/5"
            />
            <KpiCard
              icon={Brain}
              label="AI Confidence"
              value={`${Math.round((decision?.ai_confidence_score ?? 0) * 100)}%`}
              sub={decision?.analysis_engine ?? "--"}
              color={confidenceColor(decision?.ai_confidence_score ?? 0)}
              border="border-violet-500/30"
              bg="from-violet-500/15 to-violet-500/5"
            />
          </div>

          {/* LLM Provider Info Bar */}
          <div className="flex items-center gap-3 rounded-lg border border-border/20 bg-card/10 px-3 py-1.5 text-[10px]">
            <Cpu className="h-3 w-3 shrink-0 text-muted-foreground" />
            <span className="text-muted-foreground">Provider:</span>
            <span className="font-semibold text-foreground capitalize">
              {llmHealth?.provider ?? "ollama"}
            </span>
            <span className="text-muted-foreground">Model:</span>
            <span className="font-semibold text-foreground">
              {llmHealth?.model ?? "qwen3:8b"}
            </span>
            <span className="text-muted-foreground">Status:</span>
            <span
              className={
                llmHealth?.status === "healthy"
                  ? "font-semibold text-emerald-400"
                  : "font-semibold text-amber-400"
              }
            >
              {llmHealth?.status === "healthy" ? "Online" : llmHealth ? "Offline" : "Checking..."}
            </span>
            {llmHealth?.status === "healthy" && llmHealth.latency_ms > 0 && (
              <span className="ml-auto text-muted-foreground">
                {llmHealth.latency_ms.toLocaleString()} ms
              </span>
            )}
          </div>

          {/* Executive Summary */}
          {decision?.executive_summary && (
            <div className="rounded-lg border border-violet-500/25 bg-violet-500/8 p-3 space-y-1">
              <p className="text-[10px] font-bold uppercase tracking-wider text-violet-400">
                Executive Summary
              </p>
              <p className="text-[11px] text-foreground/90 leading-relaxed">
                {decision.executive_summary}
              </p>
            </div>
          )}

          {/* Root Cause Analysis */}
          {decision?.root_causes && decision.root_causes.length > 0 && (
            <div className="rounded-lg border border-border/30 bg-card/20">
              <button
                onClick={() => setRootCausesOpen((v) => !v)}
                className="w-full flex items-center justify-between px-3 py-2 text-left"
              >
                <div className="flex items-center gap-1.5">
                  <GitBranch className="h-3.5 w-3.5 text-amber-400" />
                  <p className="text-[10px] font-bold uppercase tracking-wider text-muted-foreground">
                    Root Cause Analysis
                  </p>
                  <span className="rounded-full bg-amber-500/20 px-1.5 py-0.5 text-[9px] font-bold text-amber-400">
                    {decision.root_causes.length}
                  </span>
                </div>
                {rootCausesOpen ? (
                  <ChevronUp className="h-3.5 w-3.5 text-muted-foreground" />
                ) : (
                  <ChevronDown className="h-3.5 w-3.5 text-muted-foreground" />
                )}
              </button>
              {rootCausesOpen && (
                <div className="px-3 pb-3 space-y-1.5">
                  {decision.root_causes.map((cause, i) => (
                    <div key={i} className="flex items-start gap-2">
                      <span className="mt-1.5 shrink-0 h-1.5 w-1.5 rounded-full bg-amber-400" />
                      <p className="text-[11px] text-foreground/85">{cause}</p>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* Recommended Actions */}
          {decision?.recommended_actions && decision.recommended_actions.length > 0 && (
            <div className="rounded-lg border border-border/30 bg-card/20">
              <button
                onClick={() => setActionsOpen((v) => !v)}
                className="w-full flex items-center justify-between px-3 py-2 text-left"
              >
                <div className="flex items-center gap-1.5">
                  <Lightbulb className="h-3.5 w-3.5 text-emerald-400" />
                  <p className="text-[10px] font-bold uppercase tracking-wider text-muted-foreground">
                    Recommended Actions
                  </p>
                  <span className="rounded-full bg-emerald-500/20 px-1.5 py-0.5 text-[9px] font-bold text-emerald-400">
                    {decision.recommended_actions.length}
                  </span>
                </div>
                {actionsOpen ? (
                  <ChevronUp className="h-3.5 w-3.5 text-muted-foreground" />
                ) : (
                  <ChevronDown className="h-3.5 w-3.5 text-muted-foreground" />
                )}
              </button>
              {actionsOpen && (
                <div className="px-3 pb-3">
                  {decision.recommended_actions.slice(0, 5).map((action, i) => (
                    <ActionRow key={i} action={action} />
                  ))}
                </div>
              )}
            </div>
          )}

          {/* Executive Actions */}
          {decision?.executive_actions && decision.executive_actions.length > 0 && (
            <div className="rounded-lg border border-border/30 bg-card/20">
              <button
                onClick={() => setExecActionsOpen((v) => !v)}
                className="w-full flex items-center justify-between px-3 py-2 text-left"
              >
                <div className="flex items-center gap-1.5">
                  <CheckCircle2 className="h-3.5 w-3.5 text-sky-400" />
                  <p className="text-[10px] font-bold uppercase tracking-wider text-muted-foreground">
                    Executive Actions Required
                  </p>
                  <span className="rounded-full bg-sky-500/20 px-1.5 py-0.5 text-[9px] font-bold text-sky-400">
                    {decision.executive_actions.length}
                  </span>
                </div>
                {execActionsOpen ? (
                  <ChevronUp className="h-3.5 w-3.5 text-muted-foreground" />
                ) : (
                  <ChevronDown className="h-3.5 w-3.5 text-muted-foreground" />
                )}
              </button>
              {execActionsOpen && (
                <div className="px-3 pb-3 space-y-1.5">
                  {decision.executive_actions.map((action, i) => (
                    <div key={i} className="flex items-start gap-2">
                      <CheckCircle2 className="h-3 w-3 text-sky-400 shrink-0 mt-0.5" />
                      <p className="text-[11px] text-foreground/85">{action}</p>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* Business Outcomes + Agent breakdown */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {outcomes && (
              <div className="rounded-lg border border-border/30 bg-card/15 p-3 space-y-2">
                <p className="text-[10px] font-bold uppercase tracking-wider text-muted-foreground">
                  Business Outcomes
                </p>
                <div className="space-y-1">
                  <div className="flex justify-between items-center">
                    <span className="text-[10px] text-muted-foreground">Tickets Created</span>
                    <span className="text-[11px] font-semibold text-foreground">{outcomes.tickets_created}</span>
                  </div>
                  <div className="flex justify-between items-center">
                    <span className="text-[10px] text-muted-foreground">Actions Triggered</span>
                    <span className="text-[11px] font-semibold text-foreground">{outcomes.actions_triggered}</span>
                  </div>
                  <div className="flex justify-between items-center">
                    <span className="text-[10px] text-muted-foreground">Revenue Protected</span>
                    <span className="text-[11px] font-semibold text-emerald-400">{formatInr(outcomes.revenue_protected)}</span>
                  </div>
                </div>
              </div>
            )}

            {summary?.agent_summaries && Object.keys(summary.agent_summaries).length > 0 && (
              <div className="rounded-lg border border-border/30 bg-card/15 p-3 space-y-2">
                <p className="text-[10px] font-bold uppercase tracking-wider text-muted-foreground">
                  Agent Breakdown
                </p>
                <div className="space-y-1">
                  {Object.entries(summary.agent_summaries).map(([agent, s]) => (
                    <div key={agent} className="flex items-center gap-2">
                      <span className="w-14 shrink-0 text-[9px] text-muted-foreground truncate">
                        {AGENT_LABELS[agent] ?? agent}
                      </span>
                      <div className="flex-1 h-1.5 rounded-full bg-muted/30 overflow-hidden">
                        <div
                          className="h-full rounded-full bg-violet-400/70 transition-all"
                          style={{ width: `${Math.min(100, s.avg_risk)}%` }}
                        />
                      </div>
                      <span className="w-10 text-right text-[9px] text-muted-foreground">
                        {s.high_risk}/{s.total}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>

          {/* Severity heatmap strip */}
          {summary?.severity_breakdown && (
            <div className="flex items-center gap-3 flex-wrap">
              <p className="text-[9px] font-semibold uppercase tracking-wider text-muted-foreground shrink-0">
                Severity
              </p>
              {(
                [
                  ["critical", "bg-red-500", summary.severity_breakdown.critical],
                  ["high", "bg-orange-500", summary.severity_breakdown.high],
                  ["medium", "bg-amber-500", summary.severity_breakdown.medium],
                  ["low", "bg-emerald-500", summary.severity_breakdown.low],
                ] as [string, string, number][]
              ).map(([label, bg, count]) => (
                <div key={label} className="flex items-center gap-1">
                  <span className={`h-2 w-2 rounded-sm ${bg}`} />
                  <span className="text-[9px] text-muted-foreground capitalize">
                    {label}{" "}
                    <span className="text-foreground font-semibold">{count}</span>
                  </span>
                </div>
              ))}
              <p className="ml-auto text-[9px] text-muted-foreground">
                batch: {summary.batch_id?.slice(0, 8)}
              </p>
            </div>
          )}
        </>
      )}
    </div>
  );
}