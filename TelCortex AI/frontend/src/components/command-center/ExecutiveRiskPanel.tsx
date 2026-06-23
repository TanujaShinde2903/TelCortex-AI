"use client";

import { TrendingDown, TrendingUp, Minus, ShieldAlert, Users, Wallet, Ticket, RadioTower, IndianRupee, AlertOctagon } from "lucide-react";
import type { ExecutiveRisk, CommandCenterSnapshot } from "@/lib/command-center-types";
import ProvenanceTrigger from "./ProvenanceTrigger";
import RevenueExposureHowCalculated from "./RevenueExposureHowCalculated";
import { buildRevenueExposureEstimate } from "@/lib/revenue-exposure-estimate";

type SLAHeadline = CommandCenterSnapshot["sla_headline"];

/* ── Semicircular gauge ───────────────────────────────────── */
function SemiGauge({ score }: { score: number }) {
  const R = 68;
  const cx = 100;
  const cy = 95;
  const sw = 13;
  const pct = Math.min(1, Math.max(0, score / 100));

  const color =
    score >= 70 ? "#f87171" : score >= 45 ? "#fb923c" : "#34d399";
  const glow =
    score >= 70 ? "#f87171" : score >= 45 ? "#fb923c" : "#34d399";

  // Background semicircle: left to right via top (CCW in SVG)
  const bgPath = `M ${cx - R} ${cy} A ${R} ${R} 0 0 0 ${cx + R} ${cy}`;

  // Fill arc
  const fillAngle = Math.PI * (1 - pct);
  const fillX = +(cx + R * Math.cos(fillAngle)).toFixed(2);
  const fillY = +(cy - R * Math.sin(fillAngle)).toFixed(2);
  const fillPath = pct > 0.005
    ? `M ${cx - R} ${cy} A ${R} ${R} 0 0 0 ${fillX} ${fillY}`
    : null;

  // Severity label colour
  return (
    <svg viewBox="0 0 200 108" className="w-full" aria-hidden="true">
      {/* glow filter */}
      <defs>
        <filter id="glow" x="-20%" y="-20%" width="140%" height="140%">
          <feGaussianBlur stdDeviation="3" result="blur" />
          <feMerge>
            <feMergeNode in="blur" />
            <feMergeNode in="SourceGraphic" />
          </feMerge>
        </filter>
      </defs>
      {/* track */}
      <path d={bgPath} fill="none" stroke="rgba(255,255,255,0.07)" strokeWidth={sw} strokeLinecap="round" />
      {/* fill */}
      {fillPath && (
        <path
          d={fillPath}
          fill="none"
          stroke={glow}
          strokeWidth={sw}
          strokeLinecap="round"
          filter="url(#glow)"
        />
      )}
      {/* tick marks at 0, 25, 50, 75, 100 */}
      {[0, 25, 50, 75, 100].map((v) => {
        const a = Math.PI * (1 - v / 100);
        const x1 = cx + (R - 4) * Math.cos(a);
        const y1 = cy - (R - 4) * Math.sin(a);
        const x2 = cx + (R + 4) * Math.cos(a);
        const y2 = cy - (R + 4) * Math.sin(a);
        return (
          <line key={v} x1={x1} y1={y1} x2={x2} y2={y2}
            stroke="rgba(255,255,255,0.18)" strokeWidth={1.5} />
        );
      })}
      {/* score number */}
      <text x={cx} y={cy - 6} textAnchor="middle" fontSize="30" fontWeight="800"
        fontFamily="monospace" fill={color}>{score}</text>
      {/* label */}
      <text x={cx} y={cy + 12} textAnchor="middle" fontSize="8.5"
        fill="rgba(255,255,255,0.38)" fontFamily="sans-serif">0 – 100 COMPOSITE</text>
      {/* 0 / 100 labels */}
      <text x={cx - R - 2} y={cy + 14} textAnchor="end" fontSize="8" fill="rgba(255,255,255,0.3)">0</text>
      <text x={cx + R + 2} y={cy + 14} textAnchor="start" fontSize="8" fill="rgba(255,255,255,0.3)">100</text>
    </svg>
  );
}

/* ── Trend pill ───────────────────────────────────────────── */
function TrendPill({ trend }: { trend: string }) {
  const t = trend.toLowerCase();
  if (t === "improving")
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/35 bg-emerald-500/10 px-2.5 py-1 text-[11px] font-semibold text-emerald-400">
        <TrendingDown className="h-3 w-3" /> Improving
      </span>
    );
  if (t === "critical escalation")
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-red-500/40 bg-red-500/15 px-2.5 py-1 text-[11px] font-semibold text-red-400 animate-pulse">
        <TrendingUp className="h-3 w-3" /> Critical escalation
      </span>
    );
  return (
    <span className="inline-flex items-center gap-1 rounded-full border border-border/50 bg-muted/30 px-2.5 py-1 text-[11px] font-semibold text-muted-foreground">
      <Minus className="h-3 w-3" /> Stable
    </span>
  );
}

/* ── Severity strip ───────────────────────────────────────── */
const SEV_CONFIG: Record<string, { label: string; color: string; fill: string; width: string }> = {
  severe:    { label: "Severe",    color: "text-red-400",     fill: "bg-red-500",     width: "w-full" },
  elevated:  { label: "Elevated",  color: "text-amber-400",   fill: "bg-amber-500",   width: "w-3/4"  },
  moderate:  { label: "Moderate",  color: "text-teal-400",    fill: "bg-teal-500",    width: "w-1/2"  },
  controlled:{ label: "Controlled",color: "text-emerald-400", fill: "bg-emerald-500", width: "w-1/4"  },
};

function SeverityMeter({ severity }: { severity: string }) {
  const cfg = SEV_CONFIG[severity.toLowerCase()] ?? SEV_CONFIG.moderate;
  const levels = ["controlled", "moderate", "elevated", "severe"];
  const idx = levels.indexOf(severity.toLowerCase());
  return (
    <div className="flex items-center gap-1.5">
      {levels.map((l, i) => {
        const active = i <= idx;
        const cfg2 = SEV_CONFIG[l] ?? SEV_CONFIG.moderate;
        return (
          <div
            key={l}
            className={`h-2 flex-1 rounded-full transition-all duration-500 ${
              active ? cfg2.fill : "bg-muted/25"
            }`}
          />
        );
      })}
      <span className={`text-[10px] uppercase font-bold ${cfg.color} w-20 text-right shrink-0`}>
        {cfg.label}
      </span>
    </div>
  );
}

/* ── Small metric tile ────────────────────────────────────── */
function MetricTile({
  icon,
  label,
  value,
  sub,
  accent = "text-foreground",
  border = "border-border/40",
  provenanceId,
}: {
  icon: React.ReactNode;
  label: string;
  value: string | number;
  sub: string;
  accent?: string;
  border?: string;
  provenanceId?: string;
}) {
  return (
    <div className={`rounded-xl border ${border} bg-card/20 p-3 flex flex-col gap-1`}>
      <div className="flex items-center gap-1.5 text-muted-foreground">
        {icon}
        <span className="text-[9px] font-bold uppercase tracking-wide">{label}</span>
        {provenanceId && <ProvenanceTrigger id={provenanceId} size="xs" />}
      </div>
      <p className={`text-xl font-bold tabular-nums ${accent}`}>{value}</p>
      <p className="text-[9px] text-muted-foreground leading-tight">{sub}</p>
    </div>
  );
}

/* ── SLA Penalty Exposure (rupee figure executives feel) ──── */
function SLAPenaltyExposure({ headline }: { headline: SLAHeadline }) {
  const total = headline.estimated_penalty ?? 0;
  const formatted = headline.estimated_penalty_formatted ?? `\u20b9${total.toLocaleString()}`;
  const enterprise = headline.enterprise_penalty_inr ?? 0;
  const consumer = headline.consumer_penalty_inr ?? 0;
  const towers = headline.enterprise_towers_at_risk ?? 0;
  const subs = headline.consumer_subscribers_affected ?? 0;

  // Green = ₹0, amber = < ₹1L, red = ≥ ₹1L
  const tone =
    total >= 100_000
      ? { bg: "bg-red-500/10", border: "border-red-500/40", text: "text-red-400", glow: "shadow-red-500/30" }
      : total >= 1
      ? { bg: "bg-amber-500/10", border: "border-amber-500/35", text: "text-amber-400", glow: "" }
      : { bg: "bg-emerald-500/10", border: "border-emerald-500/30", text: "text-emerald-400", glow: "" };

  return (
    <div className={`rounded-xl border ${tone.border} ${tone.bg} px-3 py-2.5 ${tone.glow}`}>
      <div className="flex items-center justify-between mb-1.5">
        <div className="flex items-center gap-1.5">
          <IndianRupee className={`h-3.5 w-3.5 ${tone.text}`} />
          <p className="text-[9px] font-bold uppercase text-muted-foreground tracking-wide">
            SLA Penalty Exposure
          </p>
          <ProvenanceTrigger id="detection.sla_penalty" size="xs" />
        </div>
        <span className="text-[9px] text-muted-foreground">last 1h</span>
      </div>
      <p className={`text-2xl font-bold tabular-nums ${tone.text}`}>{formatted}</p>
      <div className="grid grid-cols-2 gap-2 mt-2">
        <div className="rounded-md bg-card/40 border border-border/30 px-2 py-1.5">
          <p className="text-[8px] uppercase text-muted-foreground font-bold">Enterprise</p>
          <p className="text-[11px] font-bold tabular-nums text-foreground">
            ₹{enterprise.toLocaleString()}
          </p>
          <p className="text-[8px] text-muted-foreground">
            {towers} tower{towers !== 1 ? "s" : ""} below 99% CSSR
          </p>
        </div>
        <div className="rounded-md bg-card/40 border border-border/30 px-2 py-1.5">
          <p className="text-[8px] uppercase text-muted-foreground font-bold">Consumer</p>
          <p className="text-[11px] font-bold tabular-nums text-foreground">
            ₹{consumer.toLocaleString()}
          </p>
          <p className="text-[8px] text-muted-foreground">
            {subs.toLocaleString()} sub{subs !== 1 ? "s" : ""} with MOS &lt; 3.0
          </p>
        </div>
      </div>
    </div>
  );
}

/* ── Main component ───────────────────────────────────────── */
export default function ExecutiveRiskPanel({
  risk,
  slaCompliance,
  slaHeadline,
}: {
  risk: ExecutiveRisk;
  slaCompliance?: number;
  slaHeadline?: SLAHeadline;
}) {
  const score = risk.operational_risk_score;
  const scoreColor =
    score >= 70 ? "text-red-400" : score >= 45 ? "text-amber-400" : "text-emerald-400";

  const revenueEstimate =
    risk.revenue_exposure_estimate ??
    buildRevenueExposureEstimate(
      risk.impacted_subscribers,
      risk.estimated_churn_exposure_pct,
      24,
      1,
      "Estimated Revenue at Risk",
    );

  const slaFormatted =
    risk.sla_penalty_exposure >= 1000
      ? `${(risk.sla_penalty_exposure / 1000).toFixed(1)}k`
      : String(risk.sla_penalty_exposure);

  return (
    <section className="glass rounded-xl border border-border/50 overflow-hidden">
      {/* Header */}
      <div className="flex items-center justify-between gap-2 border-b border-border/40 px-4 py-3 bg-card/40">
        <div className="flex items-center gap-2">
          <ShieldAlert className="h-4 w-4 text-amber-400" />
          <h2 className="text-sm font-semibold">Executive risk intelligence</h2>
        </div>
        <TrendPill trend={risk.trend} />
      </div>

      <div className="p-4 space-y-4">
        {/* Gauge + severity */}
        <div className="flex flex-col items-center gap-2">
          <div className="w-full max-w-[220px] mx-auto relative">
            <div className="absolute top-0 right-0 z-10">
              <ProvenanceTrigger id="detection.operational_risk_score" />
            </div>
            <SemiGauge score={score} />
          </div>
          <SeverityMeter severity={risk.business_impact_severity} />
          <p className="text-[10px] text-muted-foreground text-center">
            Business impact severity
          </p>
        </div>

        {/* Metric tiles 2×2 */}
        <div className="grid grid-cols-2 gap-2">
          <MetricTile
            icon={<Users className="h-3.5 w-3.5" />}
            label="Impacted subs"
            value={risk.impacted_subscribers.toLocaleString()}
            sub="24h high-risk exposure"
            provenanceId="detection.impacted_subscribers"
          />
          <MetricTile
            icon={<TrendingUp className="h-3.5 w-3.5 text-orange-400/80" />}
            label="Churn exposure"
            value={`${risk.estimated_churn_exposure_pct}%`}
            sub="Model ARPU at risk"
            accent="text-orange-400"
            border="border-orange-500/20"
            provenanceId="detection.churn_exposure"
          />
          <MetricTile
            icon={<Wallet className="h-3.5 w-3.5" />}
            label="SLA penalty"
            value={slaFormatted}
            sub="Estimated exposure"
            provenanceId="detection.sla_penalty"
          />
          <MetricTile
            icon={<Ticket className="h-3.5 w-3.5" />}
            label="Open tickets"
            value={risk.open_incident_tickets}
            sub="Unresolved queue"
            provenanceId="detection.open_tickets"
          />
        </div>

        {/* SLA Penalty Exposure — the executive's wake-up number in rupees */}
        {slaHeadline && (
          <SLAPenaltyExposure headline={slaHeadline} />
        )}

        {/* Revenue at risk — estimate with formula disclosure */}
        <div className="space-y-1">
          <div className="flex justify-end">
            <ProvenanceTrigger id="detection.revenue_at_risk" size="xs" />
          </div>
          <RevenueExposureHowCalculated estimate={revenueEstimate} />
        </div>

        {/* SLA compliance */}
        {slaCompliance != null && (
          <div className="rounded-lg border border-teal-500/20 bg-teal-500/5 px-3 py-2 flex items-center justify-between">
            <p className="text-[11px] text-muted-foreground flex items-center gap-1">
              SLA compliance (network KPIs)
              <ProvenanceTrigger id="detection.sla_compliance" size="xs" />
            </p>
            <div className="flex items-center gap-2">
              <div className="w-20 h-1.5 rounded-full bg-muted/40 overflow-hidden">
                <div
                  className="h-full rounded-full bg-teal-400 transition-all duration-700"
                  style={{ width: `${Math.min(100, slaCompliance)}%` }}
                />
              </div>
              <span className="font-bold text-teal-400 text-[12px] tabular-nums">{slaCompliance}%</span>
            </div>
          </div>
        )}

        {/* Top offending towers (penalty drivers) */}
        {slaHeadline?.top_offending_towers && slaHeadline.top_offending_towers.length > 0 && (
          <div>
            <div className="flex items-center gap-1.5 text-muted-foreground mb-2">
              <AlertOctagon className="h-3.5 w-3.5" />
              <span className="text-[9px] font-bold uppercase tracking-wide">Top penalty drivers</span>
            </div>
            <ul className="space-y-1">
              {slaHeadline.top_offending_towers.map((t) => (
                <li
                  key={t.tower_id}
                  className="flex items-center gap-2 rounded-lg bg-red-500/5 border border-red-500/15 px-2.5 py-1.5"
                >
                  <span className="font-mono text-[10px] text-foreground/90 shrink-0">{t.tower_id}</span>
                  <span className="text-[10px] text-muted-foreground flex-1">
                    CSSR {t.cssr_pct.toFixed(2)}% · −{t.degradation_pct.toFixed(2)}pp below SLA
                  </span>
                  <span className="text-[10px] font-bold text-red-300 tabular-nums">
                    ₹{(t.penalty_inr / 1000).toFixed(1)}k
                  </span>
                </li>
              ))}
            </ul>
          </div>
        )}

        {/* Degradation zones — dot list */}
        {risk.service_degradation_zones.length > 0 && (
          <div>
            <div className="flex items-center gap-1.5 text-muted-foreground mb-2">
              <RadioTower className="h-3.5 w-3.5" />
              <span className="text-[9px] font-bold uppercase tracking-wide">Service degradation zones</span>
            </div>
            <ul className="space-y-1.5 max-h-28 overflow-y-auto">
              {risk.service_degradation_zones.map((z) => {
                const isDot =
                  z.health === "critical"
                    ? "bg-red-500"
                    : z.health === "warning"
                    ? "bg-amber-500"
                    : "bg-emerald-500";
                const textColor =
                  z.health === "critical"
                    ? "text-red-400"
                    : z.health === "warning"
                    ? "text-amber-400"
                    : "text-emerald-400";
                return (
                  <li
                    key={z.tower_id}
                    className="flex items-center gap-2 rounded-lg bg-muted/15 border border-border/25 px-2.5 py-1.5"
                  >
                    <span className={`h-2 w-2 rounded-full shrink-0 ${isDot}`} />
                    <span className="font-mono text-[10px] text-foreground/90 shrink-0">{z.tower_id}</span>
                    <span className="text-[10px] text-muted-foreground truncate flex-1">{z.zone}</span>
                    <span className={`text-[9px] font-bold uppercase shrink-0 ${textColor}`}>{z.health}</span>
                  </li>
                );
              })}
            </ul>
          </div>
        )}
      </div>
    </section>
  );
}
