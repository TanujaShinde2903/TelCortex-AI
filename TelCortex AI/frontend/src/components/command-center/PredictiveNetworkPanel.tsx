"use client";

import React from "react";
import {
  Orbit,
  Timer,
  Info,
  X,
  Cpu,
  Gauge,
  FileSearch,
} from "lucide-react";
import type { ForecastMetadata, PredictiveInsight } from "@/lib/command-center-types";
import ProvenanceTrigger from "./ProvenanceTrigger";
import ForecastAuditDrawer from "./ForecastAuditDrawer";
import { cn } from "@/lib/utils";

const FORECAST_TITLES: Record<string, string> = {
  ran_congestion: "Congestion Forecast",
  latency_qos: "Latency / QoS Forecast",
  subscriber_dissatisfaction: "Subscriber Experience Forecast",
  sla_financial: "SLA Financial Forecast",
  escalation_velocity: "Escalation Velocity Forecast",
  churn_acceleration: "Churn Acceleration Forecast",
  operations_backlog: "Operations Backlog Forecast",
  qos_trajectory: "QoS Trajectory Forecast",
};

const TYPE_LABELS: Record<string, string> = {
  ran_congestion: "RAN congestion",
  latency_qos: "Latency / QoS",
  subscriber_dissatisfaction: "Subscriber experience",
  sla_financial: "SLA financial",
  escalation_velocity: "Escalation velocity",
  churn_acceleration: "Churn acceleration",
  operations_backlog: "Operations backlog",
  qos_trajectory: "QoS trajectory",
};

const ML_SOURCES = new Set([
  "XGBoost",
  "Prophet",
  "Ensemble (XGBoost + Prophet)",
  "Ensemble",
]);

function isMlSource(source: string | undefined): boolean {
  if (!source) return false;
  if (ML_SOURCES.has(source)) return true;
  const low = source.toLowerCase();
  return low.includes("xgboost") || low.includes("prophet") || low.includes("ensemble");
}

function resolveForecastMetadata(p: PredictiveInsight): ForecastMetadata {
  if (p.forecast_metadata) return p.forecast_metadata;

  const wantsMl = p.forecast_origin === "ml" || p.id.startsWith("cong-forecast-");
  const provSource = p.provenance?.source;
  const isMl = wantsMl && isMlSource(provSource);

  return {
    prediction_source: isMl ? "prediction_service" : "Telemetry Escalation Engine",
    forecast_methodology: isMl && provSource ? provSource : "Telemetry Rule Engine",
    is_ml: isMl,
    confidence_pct: Math.round(p.confidence * 100),
    top_drivers: (p.drivers ?? []).slice(0, 5),
  };
}

function forecastTitle(p: PredictiveInsight): string {
  if (p.prediction_type && FORECAST_TITLES[p.prediction_type]) {
    return FORECAST_TITLES[p.prediction_type];
  }
  return "Incident Forecast";
}

/* ── Severity config ─────────────────────────────────────── */
type SevKey = "high" | "medium" | "low";

const SEV_CFG: Record<
  SevKey,
  {
    color: string;
    border: string;
    bg: string;
    label: string;
    tabActive: string;
    tabBorder: string;
    dot: string;
  }
> = {
  high: {
    color: "#fb923c",
    border: "border-orange-500/30",
    bg: "bg-orange-500/5",
    label: "text-orange-400",
    tabActive: "bg-orange-500/15 border-orange-500/30 text-orange-400",
    tabBorder: "border-orange-500/20",
    dot: "bg-orange-400",
  },
  medium: {
    color: "#fbbf24",
    border: "border-amber-500/25",
    bg: "bg-amber-500/5",
    label: "text-amber-400",
    tabActive: "bg-amber-500/15 border-amber-500/25 text-amber-400",
    tabBorder: "border-amber-500/20",
    dot: "bg-amber-400",
  },
  low: {
    color: "#34d399",
    border: "border-emerald-500/25",
    bg: "bg-emerald-500/5",
    label: "text-emerald-400",
    tabActive: "bg-emerald-500/15 border-emerald-500/25 text-emerald-400",
    tabBorder: "border-emerald-500/20",
    dot: "bg-emerald-400",
  },
};

function normSev(s: string): SevKey {
  const l = s.toLowerCase();
  if (l === "high") return "high";
  if (l === "medium") return "medium";
  return "low";
}

/* ── Donut gauge (SVG) ───────────────────────────────────── */
function DonutGauge({ pct, color, size = 68 }: { pct: number; color: string; size?: number }) {
  const R = size * 0.35;
  const cx = size / 2;
  const cy = size / 2;
  const circ = 2 * Math.PI * R;
  const dash = circ * Math.min(1, Math.max(0, pct / 100));
  const gap = circ - dash;
  return (
    <svg viewBox={`0 0 ${size} ${size}`} width={size} height={size} className="shrink-0" aria-hidden="true">
      <circle cx={cx} cy={cy} r={R} fill="none" stroke="rgba(255,255,255,0.07)" strokeWidth={7} />
      <circle
        cx={cx}
        cy={cy}
        r={R}
        fill="none"
        stroke={color}
        strokeWidth={7}
        strokeLinecap="round"
        strokeDasharray={`${dash.toFixed(2)} ${gap.toFixed(2)}`}
        transform={`rotate(-90 ${cx} ${cy})`}
      />
      <text
        x={cx}
        y={cy - 3}
        textAnchor="middle"
        fontSize={size * 0.2}
        fontWeight="800"
        fill={color}
        fontFamily="monospace"
      >
        {Math.round(pct)}
      </text>
      <text
        x={cx}
        y={cy + size * 0.13}
        textAnchor="middle"
        fontSize={size * 0.11}
        fill="rgba(255,255,255,0.35)"
        fontFamily="sans-serif"
      >
        %
      </text>
    </svg>
  );
}

function ForecastMetadataBlock({ meta, probability }: { meta: ForecastMetadata; probability: number }) {
  return (
    <div className="rounded-lg border border-border/30 bg-muted/10 px-2.5 py-2.5 space-y-2">
      <div className="grid grid-cols-2 gap-x-3 gap-y-2 text-[10px]">
        <div>
          <p className="text-[9px] uppercase font-bold text-muted-foreground tracking-wide">Probability</p>
          <p className="font-mono font-bold text-foreground/95 mt-0.5">{probability}%</p>
        </div>
        <div>
          <p className="text-[9px] uppercase font-bold text-muted-foreground tracking-wide flex items-center gap-0.5">
            <Cpu className="h-2.5 w-2.5" />
            Method
          </p>
          <span
            className={cn(
              "inline-flex mt-0.5 rounded-md border px-1.5 py-0.5 text-[10px] font-semibold",
              meta.is_ml
                ? "border-violet-500/30 bg-violet-500/10 text-violet-300"
                : "border-amber-500/30 bg-amber-500/10 text-amber-300",
            )}
          >
            {meta.forecast_methodology}
          </span>
        </div>
        <div>
          <p className="text-[9px] uppercase font-bold text-muted-foreground tracking-wide flex items-center gap-0.5">
            <Gauge className="h-2.5 w-2.5" />
            Confidence
          </p>
          <p className="font-mono text-teal-400 font-semibold mt-0.5">{meta.confidence_pct}%</p>
        </div>
        <div>
          <p className="text-[9px] uppercase font-bold text-muted-foreground tracking-wide">Source</p>
          <p className="text-[10px] text-foreground/85 mt-0.5 leading-snug">{meta.prediction_source}</p>
        </div>
      </div>

      {meta.top_drivers.length > 0 && (
        <div>
          <p className="text-[9px] uppercase font-bold text-muted-foreground tracking-wide mb-1">Drivers</p>
          <ul className="space-y-1">
            {meta.top_drivers.map((d) => (
              <li key={d} className="flex items-start gap-1.5 text-[10px] text-foreground/85 leading-snug">
                <span className="text-muted-foreground mt-0.5">•</span>
                <span>{d}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

/* ── Insight card ────────────────────────────────────────── */
function InsightCard({
  p,
  idx,
  onViewAudit,
}: {
  p: PredictiveInsight;
  idx: number;
  onViewAudit: (id: string) => void;
}) {
  const [showInfo, setShowInfo] = React.useState(false);
  const prob = p.probability_pct ?? Math.round(p.confidence * 100);
  const meta = resolveForecastMetadata(p);
  const title = forecastTitle(p);
  const ptype = p.prediction_type ? TYPE_LABELS[p.prediction_type] ?? p.prediction_type : null;
  const cfg = SEV_CFG[normSev(p.severity)];

  const words = p.message.trim().split(/\s+/);
  const shortMsg = words.length > 8 ? words.slice(0, 8).join(" ") + "…" : p.message;

  return (
    <article
      className={`rounded-xl border ${cfg.border} ${cfg.bg} p-4 flex flex-col gap-3 transition-transform duration-300 hover:-translate-y-0.5 animate-fade-up`}
      style={{ animationDelay: `${idx * 55}ms` }}
    >
      <div className="flex items-start gap-3">
        <div className="relative shrink-0">
          <DonutGauge pct={prob} color={cfg.color} size={66} />
          <div className="absolute -top-1 -right-1">
            <ProvenanceTrigger id={`forecast.${p.id}.probability`} size="xs" />
          </div>
        </div>
        <div className="flex-1 min-w-0">
          <p className="text-[10px] font-bold text-foreground/95 mb-0.5">{title}</p>
          {ptype && (
            <p className="text-[9px] font-black uppercase text-violet-400/90 tracking-wider mb-1">{ptype}</p>
          )}
          <div className="flex items-start justify-between gap-1">
            <p className="text-[12px] font-semibold text-foreground/90 leading-snug">{shortMsg}</p>
            <button
              onClick={() => setShowInfo((v) => !v)}
              className="shrink-0 rounded-full p-0.5 text-muted-foreground hover:text-cyan-400 hover:bg-cyan-500/10 transition-colors"
              title={showInfo ? "Hide narrative" : "Show full narrative"}
            >
              {showInfo ? <X className="h-3.5 w-3.5" /> : <Info className="h-3.5 w-3.5" />}
            </button>
          </div>
          <span className={`text-[9px] font-black uppercase tracking-widest ${cfg.label} mt-1 inline-block`}>
            {p.severity} horizon
          </span>
        </div>
      </div>

      <ForecastMetadataBlock meta={meta} probability={prob} />

      {showInfo && (
        <div className="rounded-lg border border-border/30 bg-muted/10 px-2.5 py-2 animate-fade-up text-[11px]">
          <p className="text-foreground/90 leading-snug">{p.message}</p>
        </div>
      )}

      <div className="flex flex-wrap items-center gap-1.5 pt-1 border-t border-white/5">
        <span className="inline-flex items-center gap-1 rounded-full border border-cyan-500/25 bg-cyan-500/8 px-2 py-0.5 text-[9px] font-semibold text-cyan-300/90">
          <Timer className="h-2.5 w-2.5" /> ~{p.horizon_minutes} min
        </span>
        {!meta.is_ml && (
          <span className="inline-flex items-center gap-1 rounded-md border border-amber-500/25 bg-amber-500/8 px-1.5 py-0.5 text-[9px] text-amber-300/90 font-medium">
            Telemetry rules
          </span>
        )}
        {meta.is_ml && (
          <span className="inline-flex items-center gap-1 rounded-md border border-violet-500/25 bg-violet-500/8 px-1.5 py-0.5 text-[9px] text-violet-300/90 font-medium">
            {meta.forecast_methodology}
          </span>
        )}
        <button
          type="button"
          onClick={() => onViewAudit(p.id)}
          className="ml-auto inline-flex items-center gap-1 rounded-md border border-cyan-500/30 bg-cyan-500/10 px-2 py-0.5 text-[9px] font-semibold text-cyan-300 hover:bg-cyan-500/20 transition-colors"
        >
          <FileSearch className="h-2.5 w-2.5" />
          View Forecast Details
        </button>
      </div>
    </article>
  );
}

/* ── Severity tab config ─────────────────────────────────── */
type FilterKey = "all" | SevKey;

const FILTER_TABS: { key: FilterKey; label: string; dotClass: string }[] = [
  { key: "all", label: "All", dotClass: "bg-teal-400" },
  { key: "high", label: "High", dotClass: "bg-orange-400" },
  { key: "medium", label: "Medium", dotClass: "bg-amber-400" },
  { key: "low", label: "Low", dotClass: "bg-emerald-400" },
];

/* ── Main component ──────────────────────────────────────── */
export default function PredictiveNetworkPanel({
  insights,
  executiveMode = false,
}: {
  insights: PredictiveInsight[];
  executiveMode?: boolean;
}) {
  const shown = executiveMode ? insights.slice(0, 6) : insights;
  const [activeFilter, setActiveFilter] = React.useState<FilterKey>("high");
  const [auditForecastId, setAuditForecastId] = React.useState<string | null>(null);

  const mlCount = shown.filter((p) => resolveForecastMetadata(p).is_ml).length;
  const heuristicCount = shown.length - mlCount;

  const counts: Record<FilterKey, number> = {
    all: shown.length,
    high: shown.filter((p) => normSev(p.severity) === "high").length,
    medium: shown.filter((p) => normSev(p.severity) === "medium").length,
    low: shown.filter((p) => normSev(p.severity) === "low").length,
  };

  const filtered =
    activeFilter === "all" ? shown : shown.filter((p) => normSev(p.severity) === activeFilter);

  return (
    <section className="relative overflow-hidden rounded-2xl border border-cyan-500/25 bg-gradient-to-br from-cyan-500/8 via-card/90 to-violet-500/5 p-1 command-center-glow">
      <div className="absolute top-0 right-0 w-64 h-64 bg-cyan-500/5 rounded-full blur-3xl pointer-events-none" />
      <div className="relative rounded-[14px] bg-card/40 backdrop-blur-sm border border-border/30">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-cyan-500/15 px-4 py-3">
          <div className="flex items-center gap-2">
            <div className="relative">
              <Orbit className="h-5 w-5 text-cyan-400" strokeWidth={1.5} />
              <span className="absolute -inset-1 rounded-full border border-cyan-400/20 animate-ai-pulse pointer-events-none" />
            </div>
            <div>
              <h2 className="text-sm font-semibold tracking-tight">Predictive incident intelligence</h2>
              <p className="text-[10px] text-muted-foreground">
                Telemetry rules &amp; model-backed forecasts · source-labelled
              </p>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2 text-[10px] text-muted-foreground">
            {mlCount > 0 && (
              <span className="rounded-full border border-violet-500/25 bg-violet-500/8 px-2 py-0.5 text-violet-300">
                {mlCount} ML
              </span>
            )}
            {heuristicCount > 0 && (
              <span className="rounded-full border border-amber-500/25 bg-amber-500/8 px-2 py-0.5 text-amber-300">
                {heuristicCount} telemetry
              </span>
            )}
          </div>
        </div>

        <div className="flex gap-1.5 px-4 pt-3 pb-2 flex-wrap">
          {FILTER_TABS.filter((t) => t.key === "all" || counts[t.key] > 0).map((tab) => {
            const isActive = tab.key === activeFilter;
            const sevStyle = tab.key !== "all" ? SEV_CFG[tab.key as SevKey] : null;
            return (
              <button
                key={tab.key}
                onClick={() => setActiveFilter(tab.key)}
                className={`flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-[11px] font-bold uppercase tracking-wide transition-all duration-200 ${
                  isActive
                    ? sevStyle
                      ? sevStyle.tabActive
                      : "bg-teal-500/15 border-teal-500/30 text-teal-400"
                    : "border-border/30 bg-card/10 text-muted-foreground hover:text-foreground hover:bg-card/20"
                }`}
              >
                <span
                  className={`h-1.5 w-1.5 rounded-full ${isActive ? tab.dotClass : "bg-muted-foreground/50"}`}
                />
                {tab.label}
                <span
                  className={`rounded-full border px-1.5 text-[9px] ml-0.5 ${
                    isActive
                      ? sevStyle
                        ? sevStyle.tabBorder + " " + sevStyle.label
                        : "border-teal-500/30 text-teal-400"
                      : "border-border/30 text-muted-foreground"
                  }`}
                >
                  {counts[tab.key]}
                </span>
              </button>
            );
          })}
        </div>

        <div className="px-4 pb-4">
          {filtered.length === 0 ? (
            <p className="text-sm text-muted-foreground text-center py-10">
              No{activeFilter !== "all" ? ` ${activeFilter}-priority` : ""} forecasts in this window.
            </p>
          ) : (
            <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">
              {filtered.map((p, i) => (
                <InsightCard
                  key={p.id}
                  p={p}
                  idx={i}
                  onViewAudit={setAuditForecastId}
                />
              ))}
            </div>
          )}
        </div>
      </div>

      <ForecastAuditDrawer
        forecastId={auditForecastId}
        onClose={() => setAuditForecastId(null)}
      />
    </section>
  );
}
