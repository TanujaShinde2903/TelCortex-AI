 "use client";

/**
 * PredictiveRiskCards
 * ===================
 * Renders two sections on the main dashboard:
 *
 *  A) Predictive Risk Intelligence (5 ML-backed domain cards)
 *     Churn | Fraud | Congestion | Revenue Leakage | Tower Failure
 *     Each card shows: prediction (probability %), risk_level badge,
 *     source tag, confidence bar, relative timestamp, validation dot.
 *
 *  B) Operational Metrics (5 real-time measurement cards)
 *     Active Towers | Processed CDRs | Alerts Generated |
 *     Tickets Created | Avg Execution Time
 *     These are raw database counts -- no ML involved.
 *
 * Data source: GET /api/predictions/summary?operator_id=default
 * Refresh:     on `refreshKey` change + every 30 s auto-poll
 */

import React, { useEffect, useRef } from "react";
import {
  UserMinus, Shield, Radio, DollarSign, TowerControl,
  Clock, AlertTriangle, Ticket, BarChart3, Activity,
  CheckCircle2, XCircle, RefreshCw, Brain,
  TrendingUp, Cpu, Sparkles,
} from "lucide-react";
import { useApi } from "@/hooks/useApi";
import type {
  PredictionsSummaryResponse,
  DomainPrediction,
  RiskLevel,
  PredictionSource,
  OperationalMetrics,
  TopReason,
} from "@/lib/prediction-types";
import {
  RISK_COLOR, RISK_BG, RISK_GRADIENT, RISK_BAR,
  SOURCE_BADGE, relativeTime,
} from "@/lib/prediction-types";

// ---------------------------------------------------------------------------
// Domain configuration
// ---------------------------------------------------------------------------

const DOMAIN_CONFIG = [
  {
    key:        "churn" as const,
    label:      "Churn Risk",
    Icon:       UserMinus,
    iconColor:  "text-rose-400",
    desc:       "Subscriber churn likelihood",
  },
  {
    key:        "fraud" as const,
    label:      "Fraud Risk",
    Icon:       Shield,
    iconColor:  "text-red-400",
    desc:       "CDR-level fraud probability",
  },
  {
    key:        "congestion" as const,
    label:      "Congestion Risk",
    Icon:       Radio,
    iconColor:  "text-amber-400",
    desc:       "Network congestion forecast",
  },
  {
    key:        "revenue_leakage" as const,
    label:      "Revenue Leakage",
    Icon:       DollarSign,
    iconColor:  "text-emerald-400",
    desc:       "Billing gap detection",
  },
  {
    key:        "tower_failure" as const,
    label:      "Tower Failure",
    Icon: TowerControl,
    iconColor:  "text-orange-400",
    desc:       "Infrastructure failure risk",
  },
];

// ---------------------------------------------------------------------------
// Sub-components
// ---------------------------------------------------------------------------

/** Confidence bar: horizontal fill + numeric label */
function ConfidenceBar({ value, riskLevel }: { value: number; riskLevel: RiskLevel }) {
  const barClass = RISK_BAR[riskLevel] ?? "bg-zinc-400";
  return (
    <div className="space-y-0.5">
      <div className="flex items-center justify-between text-[10px] text-muted-foreground">
        <span>Confidence</span>
        <span className="font-mono tabular-nums">{value}%</span>
      </div>
      <div className="h-1 rounded-full bg-white/10 overflow-hidden">
        <div
          className={`h-full rounded-full transition-all duration-500 ${barClass}`}
          style={{ width: `${value}%` }}
        />
      </div>
    </div>
  );
}

/** Source tag badge */
function SourceBadge({ source }: { source: PredictionSource | string }) {
  const cls = SOURCE_BADGE[source as PredictionSource]
    ?? "bg-zinc-500/15 text-zinc-400 border-zinc-500/30";
  return (
    <span className={`text-[9px] px-1.5 py-0.5 rounded border font-semibold tracking-wide uppercase ${cls}`}>
      {source}
    </span>
  );
}

/** Validation dot: green tick = validated, red X = failed */
function ValidationDot({ validated }: { validated: boolean }) {
  return validated
    ? <CheckCircle2 className="h-3 w-3 text-emerald-400 flex-shrink-0" title="Validated" />
    : <XCircle     className="h-3 w-3 text-red-400 flex-shrink-0"     title="Validation failed" />;
}

/** SHAP impact bars for the churn card */
function ShapImpactSection({ reasons, riskLevel }: { reasons: TopReason[]; riskLevel: RiskLevel }) {
  const barClass = RISK_BAR[riskLevel] ?? "bg-rose-400";
  return (
    <div className="space-y-1">
      <p className="text-[9px] uppercase tracking-wide text-muted-foreground font-bold flex items-center gap-1">
        <Sparkles className="h-2.5 w-2.5 text-violet-400" />
        SHAP top reasons
      </p>
      {reasons.map((r, i) => (
        <div key={i} className="flex items-center gap-2">
          <span
            className="text-[9px] text-foreground/70 truncate shrink-0"
            style={{ width: "7rem" }}
            title={r.feature}
          >
            {r.feature.replace(/_/g, " ")}
          </span>
          <div className="flex-1 h-1 rounded-full bg-white/10 overflow-hidden">
            <div
              className={`h-full rounded-full transition-all duration-500 ${barClass}`}
              style={{ width: `${r.impact}%` }}
            />
          </div>
          <span className="text-[9px] tabular-nums font-semibold text-foreground/80 w-7 text-right shrink-0">
            {r.impact}%
          </span>
        </div>
      ))}
    </div>
  );
}

/** Single predictive domain card */
function PredictiveDomainCard({
  pred,
  label,
  Icon,
  iconColor,
  desc,
}: {
  pred:      DomainPrediction;
  label:     string;
  Icon:      React.ComponentType<{ className?: string }>;
  iconColor: string;
  desc:      string;
}) {
  const risk        = (pred.risk_level || "LOW") as RiskLevel;
  const validated   = pred.validation?.validated ?? false;
  const confVal     = pred.validation?.confidence ?? pred.confidence ?? 0;
  const isUnavail   = pred.status === "unavailable" || pred.source === "Unavailable";
  const isError     = pred.status === "error";
  const probPct     = isUnavail ? "" : `${(pred.probability * 100).toFixed(0)}%`;
  const ago         = relativeTime(pred.timestamp);

  return (
    <div
      className={`glass rounded-xl p-4 bg-gradient-to-br ${
        isUnavail || isError ? "from-zinc-500/10 to-zinc-500/5" : RISK_GRADIENT[risk]
      } flex flex-col gap-3`}
    >
      {/* Header row */}
      <div className="flex items-start justify-between gap-2">
        <div className="flex items-center gap-2 min-w-0">
          <div className={`${iconColor} flex-shrink-0`}>
            <Icon className="h-4 w-4" />
          </div>
          <div className="min-w-0">
            <p className="text-[11px] font-semibold text-foreground truncate">{label}</p>
            <p className="text-[9px] text-muted-foreground truncate">{desc}</p>
          </div>
        </div>
        <ValidationDot validated={validated} />
      </div>

      {/* Probability + risk level */}
      <div className="flex items-baseline justify-between">
        <span
          className={`text-3xl font-bold tabular-nums ${
            isUnavail || isError ? "text-muted-foreground" : RISK_COLOR[risk]
          }`}
        >
          {probPct}
        </span>
        {!isUnavail && !isError && (
          <span
            className={`text-[10px] px-2 py-0.5 rounded-full border font-semibold uppercase tracking-wide ${RISK_BG[risk]}`}
          >
            {risk}
          </span>
        )}
        {(isUnavail || isError) && (
          <span className="text-[10px] px-2 py-0.5 rounded-full bg-zinc-500/15 text-zinc-400 border border-zinc-500/30 font-semibold uppercase tracking-wide">
            {isError ? "Error" : "N/A"}
          </span>
        )}
      </div>

      {/* Confidence bar */}
      {!isUnavail && !isError && (
        <ConfidenceBar value={confVal} riskLevel={risk} />
      )}

      {/* SHAP impact bars �?" churn domain only */}
      {(pred.domain === "churn" || pred.domain === "congestion") && !isUnavail && !isError && (() => {
        const reasons: TopReason[] = Array.isArray(pred.details?.top_reasons)
          ? (pred.details!.top_reasons as TopReason[])
          : [];
        return reasons.length > 0 ? (
          <ShapImpactSection reasons={reasons} riskLevel={risk} />
        ) : null;
      })()}

      {/* Footer: source + timestamp */}
      <div className="flex items-center justify-between gap-1 flex-wrap">
        <SourceBadge source={pred.source as PredictionSource} />
        <div className="flex items-center gap-1 text-[9px] text-muted-foreground">
          <Clock className="h-2.5 w-2.5 flex-shrink-0" />
          <span className="tabular-nums">{ago}</span>
        </div>
      </div>

      {/* Model version */}
      <p className="text-[9px] text-muted-foreground/50 truncate">
        {pred.model_version !== "N/A" ? pred.model_version : "no model"}
        {pred.entity &&
          "  " + Object.values(pred.entity).join(" / ")}
      </p>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Operational metric card (B section)
// ---------------------------------------------------------------------------

const OPERATIONAL_CONFIG: Array<{
  key:       keyof OperationalMetrics;
  label:     string;
  Icon:      React.ComponentType<{ className?: string }>;
  color:     string;
  accent:    string;
  fmt?:      (v: number) => string;
}> = [
  {
    key:    "active_towers",
    label:  "Active Towers",
    Icon: TowerControl,
    color:  "text-teal-400",
    accent: "from-teal-500/20 to-teal-500/5",
  },
  {
    key:    "processed_cdrs",
    label:  "Processed CDRs",
    Icon:   BarChart3,
    color:  "text-blue-400",
    accent: "from-blue-500/20 to-blue-500/5",
  },
  {
    key:    "alerts_generated",
    label:  "Alerts Generated",
    Icon:   AlertTriangle,
    color:  "text-amber-400",
    accent: "from-amber-500/20 to-amber-500/5",
  },
  {
    key:    "tickets_created",
    label:  "Tickets Created",
    Icon:   Ticket,
    color:  "text-violet-400",
    accent: "from-violet-500/20 to-violet-500/5",
  },
  {
    key:    "avg_execution_ms",
    label:  "Avg Execution",
    Icon:   Cpu,
    color:  "text-emerald-400",
    accent: "from-emerald-500/20 to-emerald-500/5",
    fmt:    (v) => `${v.toLocaleString()} ms`,
  },
];

function OperationalCard({
  cfg,
  value,
}: {
  cfg:   typeof OPERATIONAL_CONFIG[number];
  value: number;
}) {
  const { label, Icon, color, accent, fmt } = cfg;
  const display = fmt ? fmt(value) : value.toLocaleString();
  return (
    <div
      className={`glass rounded-xl p-4 bg-gradient-to-br ${accent} flex flex-col gap-1.5`}
    >
      <div className="flex items-center gap-2">
        <Icon className={`h-3.5 w-3.5 ${color} flex-shrink-0`} />
        <p className="text-[10px] text-muted-foreground font-medium truncate">{label}</p>
      </div>
      <p className={`text-xl font-bold tabular-nums ${color}`}>{display}</p>
      <p className="text-[9px] text-muted-foreground">Real-time measurement</p>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Skeleton placeholder
// ---------------------------------------------------------------------------

function CardSkeleton() {
  return (
    <div className="glass rounded-xl p-4 bg-gradient-to-br from-zinc-500/10 to-zinc-500/5 animate-pulse h-[152px]" />
  );
}

// ---------------------------------------------------------------------------
// Main component
// ---------------------------------------------------------------------------

interface PredictiveRiskCardsProps {
  refreshKey?: number;
  operatorId?: string;
}

export default function PredictiveRiskCards({
  refreshKey = 0,
  operatorId = "default",
}: PredictiveRiskCardsProps) {
  const { data, loading, error, execute } = useApi<PredictionsSummaryResponse>();
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const load = () =>
    execute(`/api/predictions/summary?operator_id=${operatorId}`);

  useEffect(() => {
    load();
    // Auto-refresh every 30 s
    timerRef.current = setInterval(load, 30_000);
    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
    };
  }, [refreshKey, operatorId]); // eslint-disable-line react-hooks/exhaustive-deps

  const predictions = data?.predictions;
  const operational = data?.operational;

  return (
    <div className="space-y-4">
      {/* ?? Section A: Predictive Risk Intelligence ??????????????????? */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Brain className="h-4 w-4 text-blue-400" />
          <h2 className="text-sm font-semibold text-foreground">
            Predictive Risk Intelligence
          </h2>
          <span className="text-[10px] px-2 py-0.5 rounded-full bg-blue-500/15 text-blue-300 border border-blue-500/30 font-semibold">
            ML-Powered
          </span>
        </div>
        <div className="flex items-center gap-2 text-[10px] text-muted-foreground">
          {loading && <RefreshCw className="h-3 w-3 animate-spin" />}
          {data?.generated_at && (
            <span>Updated {relativeTime(data.generated_at)}</span>
          )}
        </div>
      </div>

      {error && (
        <div className="flex items-center gap-2 text-xs text-red-400/80 bg-red-500/10 rounded-lg px-3 py-2">
          <XCircle className="h-3.5 w-3.5 flex-shrink-0" />
          <span>Failed to load predictions  {error}</span>
        </div>
      )}

      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
        {DOMAIN_CONFIG.map(({ key, label, Icon, iconColor, desc }) =>
          loading && !predictions ? (
            <CardSkeleton key={key} />
          ) : predictions?.[key] ? (
            <PredictiveDomainCard
              key={key}
              pred={predictions[key]}
              label={label}
              Icon={Icon}
              iconColor={iconColor}
              desc={desc}
            />
          ) : (
            <CardSkeleton key={key} />
          ),
        )}
      </div>

      {/* ?? Section B: Operational Metrics ???????????????????????????? */}
      <div className="flex items-center gap-2 pt-1">
        <Activity className="h-4 w-4 text-muted-foreground" />
        <h2 className="text-sm font-semibold text-foreground">
          Operational Metrics
        </h2>
        <span className="text-[10px] px-2 py-0.5 rounded-full bg-zinc-500/15 text-zinc-400 border border-zinc-500/30 font-semibold">
          Real-Time
        </span>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
        {OPERATIONAL_CONFIG.map((cfg) =>
          loading && !operational ? (
            <CardSkeleton key={cfg.key} />
          ) : (
            <OperationalCard
              key={cfg.key}
              cfg={cfg}
              value={operational?.[cfg.key] ?? 0}
            />
          ),
        )}
      </div>
    </div>
  );
}
