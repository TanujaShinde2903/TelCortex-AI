"use client";

import React from "react";
import { Activity, ShieldAlert, Zap, AlertTriangle, Radio, Info, X } from "lucide-react";
import type { IncidentIntelItem } from "@/lib/command-center-types";
import SeverityBadge from "./SeverityBadge";
import PriorityTierBadge from "./PriorityTierBadge";
import { API_URL } from "@/lib/utils";
import ProvenanceTrigger from "./ProvenanceTrigger";

/* ── Axis definitions ─────────────────────────────────────── */
const AXES: { key: keyof NonNullable<IncidentIntelItem["impact_axes"]>; label: string }[] = [
  { key: "operational_impact",        label: "Ops"   },
  { key: "customer_impact",           label: "CX"    },
  { key: "revenue_risk",              label: "Rev"   },
  { key: "churn_exposure",            label: "Churn" },
  { key: "sla_risk",                  label: "SLA"   },
  { key: "infrastructure_criticality", label: "Infra" },
];

/* ── Hex radar (pure SVG, 6 axes) ────────────────────────── */
function HexRadar({ axes, fillColor = "#14b8a6" }: { axes: number[]; fillColor?: string }) {
  const n = 6, cx = 42, cy = 42, r = 30;
  const pts = axes.map((v, i) => {
    const angle = (2 * Math.PI * i) / n - Math.PI / 2;
    const pct = Math.min(1, Math.max(0, v / 100));
    return {
      dx: cx + r * pct * Math.cos(angle),
      dy: cy + r * pct * Math.sin(angle),
      gx: cx + r * Math.cos(angle),
      gy: cy + r * Math.sin(angle),
    };
  });
  const data = pts.map((p) => `${p.dx.toFixed(1)},${p.dy.toFixed(1)}`).join(" ");
  return (
    <svg viewBox="0 0 84 84" width={72} height={72} aria-hidden="true" className="shrink-0">
      {[0.33, 0.66, 1].map((scale) => {
        const gpts = pts.map((_, i) => {
          const angle = (2 * Math.PI * i) / n - Math.PI / 2;
          return `${(cx + r * scale * Math.cos(angle)).toFixed(1)},${(cy + r * scale * Math.sin(angle)).toFixed(1)}`;
        }).join(" ");
        return <polygon key={scale} points={gpts} fill="none" stroke="rgba(255,255,255,0.08)" strokeWidth={0.8} />;
      })}
      {pts.map((p, i) => (
        <line key={i} x1={cx} y1={cy} x2={p.gx.toFixed(1)} y2={p.gy.toFixed(1)} stroke="rgba(255,255,255,0.08)" strokeWidth={0.8} />
      ))}
      <polygon points={data} fill={fillColor} fillOpacity={0.2} stroke={fillColor} strokeWidth={1.5} strokeLinejoin="round" />
      {pts.map((p, i) => <circle key={i} cx={p.dx.toFixed(1)} cy={p.dy.toFixed(1)} r={2} fill={fillColor} />)}
    </svg>
  );
}

/* ── Confidence arc ring ─────────────────────────────────── */
function ArcRing({ value, color = "#14b8a6" }: { value: number; color?: string }) {
  const R = 14, cx = 18, cy = 18;
  const circ = 2 * Math.PI * R;
  const dash = circ * Math.min(1, Math.max(0, value));
  const gap = circ - dash;
  return (
    <svg viewBox="0 0 36 36" width={36} height={36} aria-hidden="true" className="shrink-0">
      <circle cx={cx} cy={cy} r={R} fill="none" stroke="rgba(255,255,255,0.08)" strokeWidth={3} />
      <circle cx={cx} cy={cy} r={R} fill="none" stroke={color} strokeWidth={3}
        strokeLinecap="round"
        strokeDasharray={`${dash.toFixed(2)} ${gap.toFixed(2)}`}
        transform={`rotate(-90 ${cx} ${cy})`} />
      <text x={cx} y={cy + 3.5} textAnchor="middle" fontSize="7.5" fontWeight="700" fill={color} fontFamily="monospace">
        {Math.round(value * 100)}
      </text>
    </svg>
  );
}

/* ── Severity helpers ────────────────────────────────────── */
type SevKey = "all" | "critical" | "high" | "medium" | "low";

function stripeColor(severity: string) {
  const s = severity.toLowerCase();
  if (s === "critical") return "border-l-red-500    bg-red-500/3";
  if (s === "high")     return "border-l-orange-500 bg-orange-500/3";
  if (s === "medium")   return "border-l-amber-500  bg-amber-500/3";
  return                       "border-l-teal-500   bg-teal-500/3";
}

function radarColor(severity: string) {
  const s = severity.toLowerCase();
  if (s === "critical") return "#f87171";
  if (s === "high")     return "#fb923c";
  if (s === "medium")   return "#fbbf24";
  return "#14b8a6";
}

function confColor(v: number) {
  if (v >= 0.75) return "#34d399";
  if (v >= 0.55) return "#14b8a6";
  return "#fb923c";
}

function SevIcon({ severity }: { severity: string }) {
  const s = severity.toLowerCase();
  if (s === "critical") return <ShieldAlert className="h-4 w-4 text-red-400    shrink-0 mt-0.5" />;
  if (s === "high")     return <AlertTriangle className="h-4 w-4 text-orange-400 shrink-0 mt-0.5" />;
  if (s === "medium")   return <Zap className="h-4 w-4 text-amber-400  shrink-0 mt-0.5" />;
  return                       <Radio className="h-4 w-4 text-teal-400   shrink-0 mt-0.5" />;
}

/* ── Filter tab config ───────────────────────────────────── */
const FILTER_TABS: {
  key: SevKey;
  label: string;
  dot: string;
  activeClass: string;
}[] = [
  { key: "all",      label: "All",      dot: "bg-teal-400",    activeClass: "bg-teal-500/15    border-teal-500/30    text-teal-400"    },
  { key: "critical", label: "Critical", dot: "bg-red-400",     activeClass: "bg-red-500/15     border-red-500/30     text-red-400"     },
  { key: "high",     label: "High",     dot: "bg-orange-400",  activeClass: "bg-orange-500/15  border-orange-500/30  text-orange-400"  },
  { key: "medium",   label: "Medium",   dot: "bg-amber-400",   activeClass: "bg-amber-500/15   border-amber-500/30   text-amber-400"   },
  { key: "low",      label: "Low",      dot: "bg-emerald-400", activeClass: "bg-emerald-500/15 border-emerald-500/30 text-emerald-400" },
];

/* ── Incident card ───────────────────────────────────────── */
function IncidentCard({ item, executiveMode, idx }: {
  item: IncidentIntelItem;
  executiveMode: boolean;
  idx: number;
}) {
  const [showInfo, setShowInfo] = React.useState(false);
  const [remState, setRemState] = React.useState<"idle" | "loading" | "done">("idle");

  const handleRemediate = async () => {
    if (!item.source_alert_id || !item.recommended_action_type) return;
    setRemState("loading");
    try {
      await fetch(`${API_URL}/api/command-center/execute-recommended`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          action_type: item.recommended_action_type,
          alert_id: item.source_alert_id,
        }),
      });
      setRemState("done");
    } catch {
      setRemState("idle");
    }
  };

  const axisValues = item.impact_axes
    ? AXES.map(({ key }) => item.impact_axes![key] ?? 0)
    : null;

  const hotAxes = item.impact_axes
    ? AXES.filter(({ key }) => (item.impact_axes![key] ?? 0) >= 55).map(({ label }) => label)
    : [];

  // Short message: first 7 words
  const words = item.message.trim().split(/\s+/);
  const shortMsg = words.length > 7 ? words.slice(0, 7).join(" ") + "…" : item.message;

  return (
    <article
      className={`rounded-xl border border-border/35 border-l-4 ${stripeColor(item.severity)} px-3 py-2.5 transition-all duration-200 hover:border-teal-500/25 animate-fade-up`}
      style={{ animationDelay: `${Math.min(idx, 8) * 40}ms` }}
    >
      {/* Top: severity icon + badges + score */}
      <div className="flex flex-wrap items-center gap-2 mb-1.5">
        <SevIcon severity={item.severity} />
        <SeverityBadge severity={item.severity} />
        {item.ai_priority_level && <PriorityTierBadge tier={item.ai_priority_level} />}
        {item.agent_type !== "correlation" && item.agent_type !== "executive" && (
          <span className="text-[9px] font-bold uppercase tracking-wide text-muted-foreground">
            {item.agent_type.replace(/_/g, " ")}
          </span>
        )}
        {(item.autonomous_priority_score != null || item.priority_score != null) && (
          <span className="ml-auto flex items-center gap-0.5 text-[10px] font-mono text-muted-foreground">
            score {(item.autonomous_priority_score ?? item.priority_score).toFixed(0)}
            <ProvenanceTrigger id={`detection.incident.${item.id}.priority_score`} size="xs" />
          </span>
        )}
      </div>

      {/* Short message + i icon */}
      <div className="flex items-start justify-between gap-1 mb-1.5">
        <p className="text-[13px] font-semibold text-foreground/95 leading-snug">{shortMsg}</p>
        <button
          onClick={() => setShowInfo((v) => !v)}
          className="shrink-0 rounded-full p-0.5 text-muted-foreground hover:text-teal-400 hover:bg-teal-500/10 transition-colors mt-0.5"
          title={showInfo ? "Hide details" : "Show full details"}
        >
          {showInfo ? <X className="h-3.5 w-3.5" /> : <Info className="h-3.5 w-3.5" />}
        </button>
      </div>

      {/* Expanded full details */}
      {showInfo && (
        <div className="rounded-lg border border-border/30 bg-muted/10 px-2.5 py-2 mb-2 space-y-1.5 animate-fade-up">
          <p className="text-[12px] text-foreground/90 leading-snug">{item.message}</p>
          {item.negotiation_notes && item.negotiation_notes.length > 0 && (
            <p className="text-[10px] text-violet-400/80 font-medium">
              Multi-agent: {item.negotiation_notes.join(" · ")}
            </p>
          )}
          {item.priority_confidence != null && (
            <p className="text-[10px] font-mono text-muted-foreground">
              Confidence:{" "}
              <span style={{ color: confColor(item.priority_confidence) }}>
                {(item.priority_confidence * 100).toFixed(0)}%
              </span>
            </p>
          )}
        </div>
      )}

      {/* Radar + confidence (non-executive) */}
      {!executiveMode && axisValues && (
        <div className="flex items-start gap-3 mt-1">
          <HexRadar axes={axisValues} fillColor={radarColor(item.severity)} />
          <div className="flex flex-col gap-1.5 flex-1 min-w-0">
            {hotAxes.length > 0 && (
              <div className="flex flex-wrap gap-1">
                {hotAxes.map((label) => (
                  <span key={label}
                    className="text-[9px] rounded-md border border-teal-500/25 bg-teal-500/8 px-1.5 py-0.5 font-bold uppercase text-teal-300/90">
                    {label}
                  </span>
                ))}
              </div>
            )}
            {item.priority_confidence != null && (
              <div className="flex items-center gap-1.5">
                <ArcRing value={item.priority_confidence} color={confColor(item.priority_confidence)} />
                <span className="text-[9px] text-muted-foreground">confidence</span>
                <ProvenanceTrigger id={`detection.incident.${item.id}.confidence`} size="xs" />
              </div>
            )}
          </div>
        </div>
      )}

      {/* Executive: compact confidence */}
      {executiveMode && item.priority_confidence != null && !showInfo && (
        <div className="flex items-center gap-2 mt-1">
          <ArcRing value={item.priority_confidence} color={confColor(item.priority_confidence)} />
          <span className="text-[10px] text-muted-foreground">{Math.round(item.priority_confidence * 100)}% confidence</span>
          <ProvenanceTrigger id={`detection.incident.${item.id}.confidence`} size="xs" />
        </div>
      )}

      {/* Auto-Remediate button */}
      {item.source_alert_id != null && item.recommended_action_type && (
        <button
          onClick={handleRemediate}
          disabled={remState !== "idle"}
          className="mt-2 w-full rounded-md border border-teal-500/30 bg-teal-500/10 text-teal-300 text-[9px] font-bold py-1 transition-colors hover:bg-teal-500/20 disabled:opacity-50"
        >
          {remState === "loading"
            ? "Remediating…"
            : remState === "done"
            ? "Remediated ✓"
            : `Auto-Remediate (${item.recommended_action_type.replace(/_/g, " ")})`}
        </button>
      )}
    </article>
  );
}

/* ── Main component ──────────────────────────────────────── */
export default function LiveIncidentIntelligence({
  items,
  executiveMode = false,
}: {
  items: IncidentIntelItem[];
  executiveMode?: boolean;
}) {
  const visible = executiveMode ? items.slice(0, 8) : items;
  const [activeFilter, setActiveFilter] = React.useState<SevKey>("all");

  // Counts per severity
  const counts = React.useMemo(() => {
    const c: Record<SevKey, number> = { all: visible.length, critical: 0, high: 0, medium: 0, low: 0 };
    visible.forEach((item) => {
      const s = item.severity.toLowerCase() as SevKey;
      if (s in c) c[s]++;
      else c.low++;
    });
    return c;
  }, [visible]);

  const filtered = activeFilter === "all"
    ? visible
    : visible.filter((item) => item.severity.toLowerCase() === activeFilter);

  return (
    <section className="glass rounded-xl border border-border/50 overflow-hidden flex flex-col min-h-[300px]">
      {/* Header */}
      <div className="flex items-center justify-between gap-2 border-b border-border/40 px-4 py-3.5 bg-card/40">
        <div className="flex items-center gap-2">
          <Activity className="h-4 w-4 text-teal-400" />
          <div>
            <h2 className="text-sm font-semibold tracking-tight">Live AI incident intelligence</h2>
            <p className="text-[10px] text-muted-foreground">
              {executiveMode
                ? "Priority incidents · P1–P4 autonomous scores"
                : "Autonomous P1–P4 prioritization · multi-axis impact scoring"}
            </p>
          </div>
        </div>
        {/* Pulsing live badge */}
        <span className="inline-flex items-center gap-1.5 rounded-full border border-teal-500/25 bg-teal-500/5 px-2.5 py-1 text-[10px] font-semibold text-teal-400">
          <span className="h-1.5 w-1.5 rounded-full bg-teal-400 animate-pulse" />
          {items.length} live
        </span>
      </div>

      {/* Severity filter tab bar */}
      <div className="flex gap-1.5 px-3 pt-3 pb-1 flex-wrap">
        {FILTER_TABS.filter((t) => t.key === "all" || counts[t.key] > 0).map((tab) => {
          const isActive = tab.key === activeFilter;
          return (
            <button
              key={tab.key}
              onClick={() => setActiveFilter(tab.key)}
              className={`flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-[11px] font-bold uppercase tracking-wide transition-all duration-200 ${
                isActive
                  ? tab.activeClass
                  : "border-border/30 bg-card/10 text-muted-foreground hover:text-foreground hover:bg-card/20"
              }`}
            >
              <span className={`h-1.5 w-1.5 rounded-full ${isActive ? tab.dot : "bg-muted-foreground/40"} ${tab.key === "critical" && isActive ? "animate-pulse" : ""}`} />
              {tab.label}
              <span className={`rounded-full border px-1.5 text-[9px] ml-0.5 ${
                isActive ? "border-current opacity-70" : "border-border/30 text-muted-foreground"
              }`}>
                {counts[tab.key]}
              </span>
            </button>
          );
        })}
      </div>

      {/* Cards list */}
      <div className={`flex-1 overflow-y-auto p-3 space-y-2.5 ${executiveMode ? "max-h-[420px]" : "max-h-[560px]"}`}>
        {filtered.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-12 gap-3 text-center">
            <div className="rounded-full border border-border/30 bg-muted/10 p-4">
              <Activity className="h-6 w-6 text-muted-foreground/40" />
            </div>
            <p className="text-sm text-muted-foreground">
              {activeFilter === "all"
                ? "No active correlated incidents — platform operating within modelled thresholds."
                : `No ${activeFilter} incidents currently active.`}
            </p>
          </div>
        ) : (
          filtered.map((item, i) => (
            <IncidentCard key={item.id} item={item} executiveMode={executiveMode} idx={i} />
          ))
        )}
      </div>
    </section>
  );
}
