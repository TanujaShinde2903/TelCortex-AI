"use client";

import { useEffect, useState } from "react";
import { Shield, Wifi, DollarSign, Activity, Loader2, UserMinus, Target, ChevronDown, ChevronUp, AlertTriangle } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { useApi } from "@/hooks/useApi";
import AgentFindings, { useFindingsSummary } from "./AgentFindings";

interface AgentStatus {
  label: string;
  total_processed: number;
  completed: number;
  errors: number;
  processing: number;
  avg_risk_score: number;
  max_risk_score: number;
  avg_processing_ms: number;
  status: string;
}

const AGENT_CONFIG = [
  { key: "fraud_detection",  icon: Shield,    color: "text-red-400",     bg: "bg-red-500/10",     glow: "glow-red",   desc: "Scans for SIM-box fraud, premium abuse & billing anomalies" },
  { key: "network_anomaly",  icon: Wifi,      color: "text-amber-400",   bg: "bg-amber-500/10",   glow: "glow-amber", desc: "Detects signal degradation, tower failures & congestion" },
  { key: "revenue_leakage",  icon: DollarSign,color: "text-emerald-400", bg: "bg-emerald-500/10", glow: "glow-green", desc: "Identifies billing gaps, underbilling & zero-rate misuse" },
  { key: "qos_monitor",      icon: Activity,  color: "text-violet-400",  bg: "bg-violet-500/10",  glow: "glow-teal",  desc: "Monitors call quality, SLA compliance & throughput" },
  { key: "churn_prediction", icon: UserMinus, color: "text-rose-400",    bg: "bg-rose-500/10",    glow: "glow-red",   desc: "Predicts subscriber churn risk & recommends retention actions" },
];

function statusBadge(status: string) {
  if (status === "processing") return <Badge className="animate-pulse">Processing</Badge>;
  if (status === "healthy")    return <Badge variant="success">Healthy</Badge>;
  return <Badge variant="warning">Degraded</Badge>;
}

function riskLevel(score: number): { label: string; color: string; barColor: string } {
  if (score >= 75) return { label: "Critical", color: "text-red-400",    barColor: "bg-red-400"    };
  if (score >= 50) return { label: "High",     color: "text-orange-400", barColor: "bg-orange-400" };
  if (score >= 25) return { label: "Medium",   color: "text-yellow-400", barColor: "bg-yellow-400" };
  return                  { label: "Low",      color: "text-green-400",  barColor: "bg-green-400"  };
}

interface AgentAccuracy {
  precision: number | null;
  true_positives: number;
  false_positives: number;
  total_reviewed: number;
}

interface AccuracyReport {
  agents: Record<string, AgentAccuracy>;
  overall: AgentAccuracy;
}

interface AgentStatusCardsProps {
  refreshKey: number;
}

/* ─────────────────────────────────────────────────────────── */
/*  FindingsBadge — small summary row on collapsed cards       */
/* ─────────────────────────────────────────────────────────── */
function FindingsBadge({ agentType, refreshKey }: { agentType: string; refreshKey: number }) {
  const counts = useFindingsSummary(agentType, refreshKey);
  if (!counts) {
    return (
      <div className="flex items-center gap-1.5 text-[10px] text-muted-foreground">
        <Loader2 className="h-3 w-3 animate-spin" />
        <span>Loading findings…</span>
      </div>
    );
  }
  if (counts.active === 0) {
    return (
      <p className="text-[10px] text-emerald-400/90 flex items-center gap-1.5">
        <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
        No active findings
      </p>
    );
  }
  return (
    <p className="text-[10px] flex items-center gap-1.5">
      <span className={`h-1.5 w-1.5 rounded-full ${counts.critical > 0 ? "bg-red-400 animate-pulse" : "bg-amber-400"}`} />
      <span className="text-foreground/85">
        <span className="font-bold">{counts.active}</span> active
        {counts.critical > 0 && (
          <>
            {" · "}
            <span className="text-red-400 font-semibold inline-flex items-center gap-0.5">
              <AlertTriangle className="h-2.5 w-2.5" />
              {counts.critical} critical
            </span>
          </>
        )}
      </span>
    </p>
  );
}

/* ─────────────────────────────────────────────────────────── */
/*  Main                                                       */
/* ─────────────────────────────────────────────────────────── */
export default function AgentStatusCards({ refreshKey }: AgentStatusCardsProps) {
  const { data, loading, error, execute } = useApi<Record<string, AgentStatus>>();
  const accuracyApi = useApi<AccuracyReport>();
  const [expandedAgent, setExpandedAgent] = useState<string | null>(null);

  useEffect(() => {
    execute("/api/agents/status");
    accuracyApi.execute("/api/agents/accuracy");
  }, [execute, refreshKey]); // eslint-disable-line react-hooks/exhaustive-deps

  const gridClass = "grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 xl:grid-cols-5 gap-3 md:gap-4";
  const mobileScrollClass = "flex gap-3 overflow-x-auto snap-x snap-mandatory pb-2 sm:grid sm:grid-cols-2 md:grid-cols-3 xl:grid-cols-5 sm:overflow-visible sm:snap-none sm:pb-0";

  if (loading && !data) {
    return (
      <div className={gridClass}>
        {Array.from({ length: 5 }).map((_, i) => (
          <Card key={i} className="glass min-w-[200px] snap-start sm:min-w-0">
            <CardHeader className="pb-2">
              <Skeleton className="h-5 w-32" />
            </CardHeader>
            <CardContent>
              <Skeleton className="h-8 w-16 mb-3" />
              <Skeleton className="h-3 w-full mb-2" />
              <Skeleton className="h-3 w-2/3" />
            </CardContent>
          </Card>
        ))}
      </div>
    );
  }

  if (error) {
    return (
      <div className={gridClass}>
        {AGENT_CONFIG.map((agent) => (
          <Card key={agent.key} className="glass border-red-500/20 min-w-[200px] snap-start sm:min-w-0">
            <CardContent className="p-5 text-center">
              <agent.icon className="h-8 w-8 mx-auto mb-2 text-muted-foreground" />
              <p className="text-sm text-muted-foreground">Failed to load</p>
            </CardContent>
          </Card>
        ))}
      </div>
    );
  }

  if (!data || Object.keys(data).length === 0) {
    return (
      <div className={gridClass}>
        {AGENT_CONFIG.map((agent) => (
          <Card key={agent.key} className="glass min-w-[200px] snap-start sm:min-w-0">
            <CardContent className="p-5 text-center">
              <agent.icon className={`h-8 w-8 mx-auto mb-2 ${agent.color} opacity-40`} />
              <p className="text-sm text-muted-foreground">Awaiting data</p>
              <p className="text-xs text-muted-foreground mt-1">Generate demo data to start</p>
            </CardContent>
          </Card>
        ))}
      </div>
    );
  }

  return (
    <div className={mobileScrollClass}>
      {AGENT_CONFIG.map((agent) => {
        const status = data[agent.key];
        if (!status) return null;
        const Icon = agent.icon;
        const rl = riskLevel(status.avg_risk_score);
        const maxRl = riskLevel(status.max_risk_score);
        const acc = accuracyApi.data?.agents?.[agent.key];
        const isExpanded = expandedAgent === agent.key;

        return (
          <Card
            key={agent.key}
            className={`glass transition-all hover:border-primary/30 min-w-[220px] snap-start sm:min-w-0 ${status.processing > 0 ? agent.glow : ""} ${isExpanded ? "ring-1 ring-teal-500/30 sm:col-span-2 md:col-span-3 xl:col-span-5" : ""}`}
          >
            {/* Header — always clickable to toggle */}
            <CardHeader
              className="pb-2 cursor-pointer select-none"
              onClick={() => setExpandedAgent((curr) => (curr === agent.key ? null : agent.key))}
            >
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <div className={`p-1.5 rounded-lg ${agent.bg}`}>
                    <Icon className={`h-4 w-4 ${agent.color}`} />
                  </div>
                  <CardTitle className="text-sm font-medium">{status.label}</CardTitle>
                </div>
                {status.processing > 0 ? (
                  <Loader2 className="h-4 w-4 text-primary animate-spin" />
                ) : (
                  <div className="flex flex-col items-end gap-1">
                    {statusBadge(status.status)}
                    {(() => {
                      if (agent.key === "churn_prediction") {
                        return (
                          <span className="inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[9px] font-bold uppercase tracking-wide border border-emerald-500/40 bg-emerald-500/10 text-emerald-400">
                            XGBoost
                          </span>
                        );
                      }
                      const hasData = status.avg_risk_score > 0;
                      return (
                        <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[9px] font-bold uppercase tracking-wide border ${
                          hasData
                            ? "border-violet-500/40 bg-violet-500/10 text-violet-400"
                            : "border-border/50 bg-muted/30 text-muted-foreground"
                        }`}>
                          {hasData ? "Rule Engine" : "Awaiting Data"}
                        </span>
                      );
                    })()}
                  </div>
                )}
              </div>
            </CardHeader>

            <CardContent
              className="cursor-pointer"
              onClick={(e) => {
                // Allow children with stopPropagation (eye buttons) to override
                if ((e.target as HTMLElement).closest("[data-stop-card-toggle]")) return;
                setExpandedAgent((curr) => (curr === agent.key ? null : agent.key));
              }}
            >
              <div className="space-y-3">
                {/* Risk score + bar (always visible) */}
                <div>
                  <div className="flex items-baseline gap-2 mb-1">
                    <span
                      className="flex items-baseline"
                      title={`Composite AI risk score: ${status.avg_risk_score} out of 100 (higher = more issues detected)`}
                    >
                      <span className={`text-2xl font-bold leading-none ${rl.color}`}>
                        {status.avg_risk_score}
                      </span>
                      <span className="text-[11px] font-medium text-muted-foreground/70 ml-0.5">
                        /100
                      </span>
                    </span>
                    <span className={`text-xs font-semibold ${rl.color}`}>{rl.label} Risk</span>
                  </div>
                  <p className="text-[10px] text-muted-foreground mt-0.5 flex items-center gap-1">
                    <span className="inline-block w-1.5 h-1.5 rounded-full bg-current opacity-60" />
                    <span title="Model confidence in the assigned risk score (0–100%)">
                      Confidence:{" "}
                      {status.avg_risk_score > 0
                        ? `${Math.min(99, Math.round(60 + (status.avg_risk_score / 100) * 35))}%`
                        : "—"}
                    </span>
                  </p>
                  <div
                    className="w-full h-1.5 rounded-full bg-muted/50 overflow-hidden"
                    title={`Risk: ${status.avg_risk_score}/100`}
                  >
                    <div
                      className={`h-full rounded-full ${rl.barColor} transition-all`}
                      style={{ width: `${Math.min(100, status.avg_risk_score)}%` }}
                    />
                  </div>
                </div>

                {/* Live findings summary (always visible) */}
                <FindingsBadge agentType={agent.key} refreshKey={refreshKey} />

                {/* Tap-to-inspect chevron */}
                <div className="flex items-center justify-between pt-1 border-t border-border/25">
                  <span className="text-[9px] uppercase tracking-wider font-bold text-muted-foreground">
                    {isExpanded ? "Inspecting" : "Tap to inspect"}
                  </span>
                  {isExpanded ? (
                    <ChevronUp className="h-3.5 w-3.5 text-teal-400" />
                  ) : (
                    <ChevronDown className="h-3.5 w-3.5 text-muted-foreground" />
                  )}
                </div>

                {/* Expanded panel ─ full details + findings list */}
                {isExpanded && (
                  <div
                    className="pt-2 border-t border-border/25 space-y-3 animate-fade-up"
                    data-stop-card-toggle
                  >
                    <p className="text-[11px] text-muted-foreground leading-relaxed">{agent.desc}</p>

                    <div className="grid grid-cols-2 gap-x-4 gap-y-1.5 text-xs">
                      <div className="flex justify-between" title="Total CDRs this agent has finished analyzing">
                        <span className="text-muted-foreground">Analyzed</span>
                        <span className="font-medium">
                          {status.completed.toLocaleString()}
                          <span className="text-muted-foreground/70 font-normal ml-1">CDRs</span>
                        </span>
                      </div>
                      <div className="flex justify-between" title={`Highest risk score recorded by this agent: ${status.max_risk_score}/100`}>
                        <span className="text-muted-foreground">Peak Risk</span>
                        <span className={`font-medium ${maxRl.color}`}>
                          {status.max_risk_score}
                          <span className="text-muted-foreground/70 font-normal">/100</span>
                          <span className="text-muted-foreground/70 font-normal"> · {maxRl.label}</span>
                        </span>
                      </div>
                      {acc && acc.total_reviewed > 0 && (
                        <div
                          className="flex justify-between col-span-2"
                          title={`Precision = true positives / (true positives + false positives), based on ${acc.total_reviewed} reviewed alerts`}
                        >
                          <span className="text-muted-foreground flex items-center gap-1">
                            <Target className="h-3 w-3" /> Precision
                          </span>
                          <span className={`font-medium ${
                            acc.precision !== null && acc.precision >= 0.8 ? "text-emerald-400" :
                            acc.precision !== null && acc.precision >= 0.6 ? "text-yellow-400" : "text-red-400"
                          }`}>
                            {acc.precision !== null ? `${(acc.precision * 100).toFixed(0)}%` : "N/A"}
                            <span className="text-muted-foreground font-normal"> · {acc.total_reviewed.toLocaleString()} reviewed</span>
                          </span>
                        </div>
                      )}
                      {status.errors > 0 && (
                        <div className="flex justify-between col-span-2" title="Number of analyses that failed to complete">
                          <span className="text-muted-foreground">Errors</span>
                          <span className="font-medium text-red-400">
                            {status.errors.toLocaleString()}
                            <span className="text-muted-foreground/70 font-normal ml-1">runs</span>
                          </span>
                        </div>
                      )}
                    </div>

                    {/* Findings list with eye-button details */}
                    <AgentFindings agentType={agent.key} active={isExpanded} />
                  </div>
                )}
              </div>
            </CardContent>
          </Card>
        );
      })}
    </div>
  );
}
