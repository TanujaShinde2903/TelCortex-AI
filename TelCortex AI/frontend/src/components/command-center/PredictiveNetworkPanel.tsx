"use client";

import React from "react";
import { Orbit, Timer, BrainCircuit, Radio, Activity, TrendingUp, Zap, ShieldAlert, AlertTriangle, BarChart2, Info, X } from "lucide-react";
import type { PredictiveInsight } from "@/lib/command-center-types";

/* ── Driver icon map ─────────────────────────────────────── */
const DRIVER_ICONS: Record<string, { Icon: typeof Radio; color: string }> = {
  "ran_congestion": { Icon: Radio,        color: "text-orange-400" },
  "latency":        { Icon: Activity,      color: "text-amber-400"  },
  "packet-loss":    { Icon: AlertTriangle, color: "text-red-400"    },
  "drop-call":      { Icon: TrendingUp,    color: "text-red-400"    },
  "signal":         { Icon: Radio,         color: "text-cyan-400"   },
  "sla":            { Icon: ShieldAlert,   color: "text-violet-400" },
  "fraud":          { Icon: Zap,           color: "text-rose-400"   },
  "churn":          { Icon: BarChart2,     color: "text-orange-400" },
  "scheduler":      { Icon: Timer,         color: "text-teal-400"   },
};

function getDriverIcon(driver: string) {
  const key = Object.keys(DRIVER_ICONS).find((k) => driver.toLowerCase().includes(k));
  return key ? DRIVER_ICONS[key] : { Icon: Activity, color: "text-teal-400" };
}

const TYPE_LABELS: Record<string, string> = {
  ran_congestion:             "RAN congestion",
  latency_qos:                "Latency / QoS",
  subscriber_dissatisfaction: "Subscriber experience",
  sla_financial:              "SLA financial",
  escalation_velocity:        "Escalation velocity",
  churn_acceleration:         "Churn acceleration",
  operations_backlog:         "Operations backlog",
  qos_trajectory:             "QoS trajectory",
};

/* ── Severity config ─────────────────────────────────────── */
type SevKey = "high" | "medium" | "low";

const SEV_CFG: Record<SevKey, {
  color: string; border: string; bg: string; label: string;
  tabActive: string; tabBorder: string; dot: string;
}> = {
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
  if (l === "high")   return "high";
  if (l === "medium") return "medium";
  return "low";
}

/* ── Donut gauge (SVG) ───────────────────────────────────── */
function DonutGauge({ pct, color, size = 68 }: { pct: number; color: string; size?: number }) {
  const R = size * 0.35;
  const cx = size / 2, cy = size / 2;
  const circ = 2 * Math.PI * R;
  const dash = circ * Math.min(1, Math.max(0, pct / 100));
  const gap = circ - dash;
  return (
    <svg viewBox={`0 0 ${size} ${size}`} width={size} height={size} className="shrink-0" aria-hidden="true">
      <circle cx={cx} cy={cy} r={R} fill="none" stroke="rgba(255,255,255,0.07)" strokeWidth={7} />
      <circle cx={cx} cy={cy} r={R} fill="none" stroke={color} strokeWidth={7}
        strokeLinecap="round"
        strokeDasharray={`${dash.toFixed(2)} ${gap.toFixed(2)}`}
        transform={`rotate(-90 ${cx} ${cy})`} />
      <text x={cx} y={cy - 3} textAnchor="middle" fontSize={size * 0.2} fontWeight="800"
        fill={color} fontFamily="monospace">{Math.round(pct)}</text>
      <text x={cx} y={cy + size * 0.13} textAnchor="middle" fontSize={size * 0.11}
        fill="rgba(255,255,255,0.35)" fontFamily="sans-serif">%</text>
    </svg>
  );
}

/* ── Insight card ────────────────────────────────────────── */
function InsightCard({ p, idx }: { p: PredictiveInsight; idx: number }) {
  const [showInfo, setShowInfo] = React.useState(false);
  const prob = p.probability_pct ?? Math.round(p.confidence * 100);
  const ptype = p.prediction_type ? TYPE_LABELS[p.prediction_type] ?? p.prediction_type : null;
  const cfg = SEV_CFG[normSev(p.severity)];

  // Short message: first 8 words
  const words = p.message.trim().split(/\s+/);
  const shortMsg = words.length > 8 ? words.slice(0, 8).join(" ") + "…" : p.message;

  return (
    <article
      className={`rounded-xl border ${cfg.border} ${cfg.bg} p-4 flex flex-col gap-3 transition-transform duration-300 hover:-translate-y-0.5 animate-fade-up`}
      style={{ animationDelay: `${idx * 55}ms` }}
    >
      {/* Top row: donut + type + short message + i-icon */}
      <div className="flex items-start gap-3">
        <DonutGauge pct={prob} color={cfg.color} size={66} />
        <div className="flex-1 min-w-0">
          {ptype && (
            <p className="text-[9px] font-black uppercase text-violet-400/90 tracking-wider mb-1">{ptype}</p>
          )}
          <div className="flex items-start justify-between gap-1">
            <p className="text-[12px] font-semibold text-foreground/90 leading-snug">
              {shortMsg}
            </p>
            <button
              onClick={() => setShowInfo((v) => !v)}
              className="shrink-0 rounded-full p-0.5 text-muted-foreground hover:text-cyan-400 hover:bg-cyan-500/10 transition-colors"
              title={showInfo ? "Hide details" : "Full forecast details"}
            >
              {showInfo ? <X className="h-3.5 w-3.5" /> : <Info className="h-3.5 w-3.5" />}
            </button>
          </div>
          <span className={`text-[9px] font-black uppercase tracking-widest ${cfg.label} mt-1 inline-block`}>
            {p.severity} horizon
          </span>
        </div>
      </div>

      {/* Expanded full details */}
      {showInfo && (
        <div className="rounded-lg border border-border/30 bg-muted/10 px-2.5 py-2 space-y-1.5 animate-fade-up text-[11px]">
          <p className="text-foreground/90 leading-snug">{p.message}</p>
          <p className="text-muted-foreground">
            Forecast confidence: <span className="font-mono text-teal-400">{(p.confidence * 100).toFixed(0)}%</span>
          </p>
        </div>
      )}

      {/* Bottom: horizon chip + driver chips */}
      <div className="flex flex-wrap items-center gap-1.5 pt-1 border-t border-white/5">
        <span className="inline-flex items-center gap-1 rounded-full border border-cyan-500/25 bg-cyan-500/8 px-2 py-0.5 text-[9px] font-semibold text-cyan-300/90">
          <Timer className="h-2.5 w-2.5" /> ~{p.horizon_minutes} min
        </span>
        {p.drivers?.slice(0, 4).map((d) => {
          const { Icon, color } = getDriverIcon(d);
          return (
            <span key={d} className="inline-flex items-center gap-1 rounded-md border border-border/30 bg-muted/15 px-1.5 py-0.5 text-[9px] text-muted-foreground">
              <Icon className={`h-2.5 w-2.5 ${color}`} />
              {d.length > 26 ? d.slice(0, 26) + "…" : d}
            </span>
          );
        })}
      </div>
    </article>
  );
}

/* ── Severity tab config ─────────────────────────────────── */
type FilterKey = "all" | SevKey;

const FILTER_TABS: { key: FilterKey; label: string; dotClass: string }[] = [
  { key: "all",    label: "All",    dotClass: "bg-teal-400"    },
  { key: "high",   label: "High",   dotClass: "bg-orange-400"  },
  { key: "medium", label: "Medium", dotClass: "bg-amber-400"   },
  { key: "low",    label: "Low",    dotClass: "bg-emerald-400" },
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

  // Counts per severity
  const counts: Record<FilterKey, number> = {
    all: shown.length,
    high:   shown.filter((p) => normSev(p.severity) === "high").length,
    medium: shown.filter((p) => normSev(p.severity) === "medium").length,
    low:    shown.filter((p) => normSev(p.severity) === "low").length,
  };

  const filtered = activeFilter === "all"
    ? shown
    : shown.filter((p) => normSev(p.severity) === activeFilter);

  return (
    <section className="relative overflow-hidden rounded-2xl border border-cyan-500/25 bg-gradient-to-br from-cyan-500/8 via-card/90 to-violet-500/5 p-1 command-center-glow">
      <div className="absolute top-0 right-0 w-64 h-64 bg-cyan-500/5 rounded-full blur-3xl pointer-events-none" />
      <div className="relative rounded-[14px] bg-card/40 backdrop-blur-sm border border-border/30">
        {/* Header */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-cyan-500/15 px-4 py-3">
          <div className="flex items-center gap-2">
            <div className="relative">
              <Orbit className="h-5 w-5 text-cyan-400" strokeWidth={1.5} />
              <span className="absolute -inset-1 rounded-full border border-cyan-400/20 animate-ai-pulse pointer-events-none" />
            </div>
            <div>
              <h2 className="text-sm font-semibold tracking-tight">Predictive incident intelligence</h2>
              <p className="text-[10px] text-muted-foreground">
                Escalation engine · correlated telemetry · calibrated probabilities
              </p>
            </div>
          </div>
          <div className="flex items-center gap-1 text-[10px] text-muted-foreground">
            <BrainCircuit className="h-3.5 w-3.5 text-violet-400" />
            <span>Model-driven forecasts</span>
          </div>
        </div>

        {/* Severity filter tab bar */}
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
                    ? (sevStyle ? sevStyle.tabActive : "bg-teal-500/15 border-teal-500/30 text-teal-400")
                    : "border-border/30 bg-card/10 text-muted-foreground hover:text-foreground hover:bg-card/20"
                }`}
              >
                <span className={`h-1.5 w-1.5 rounded-full ${isActive ? tab.dotClass : "bg-muted-foreground/50"}`} />
                {tab.label}
                <span className={`rounded-full border px-1.5 text-[9px] ml-0.5 ${
                  isActive
                    ? (sevStyle ? sevStyle.tabBorder + " " + sevStyle.label : "border-teal-500/30 text-teal-400")
                    : "border-border/30 text-muted-foreground"
                }`}>
                  {counts[tab.key]}
                </span>
              </button>
            );
          })}
        </div>

        {/* Cards */}
        <div className="px-4 pb-4">
          {filtered.length === 0 ? (
            <p className="text-sm text-muted-foreground text-center py-10">
              No{activeFilter !== "all" ? ` ${activeFilter}-priority` : ""} forecasts — predictive models idle.
            </p>
          ) : (
            <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">
              {filtered.map((p, i) => <InsightCard key={p.id} p={p} idx={i} />)}
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
