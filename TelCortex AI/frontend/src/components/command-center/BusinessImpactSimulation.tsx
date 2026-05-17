"use client";

import React from "react";
import { TrendingUp, Users, Percent, Headphones, Gauge, Sparkles, IndianRupee } from "lucide-react";
import type { BusinessImpactSimulation as BIS } from "@/lib/command-center-types";
import ConfidenceBar from "./ConfidenceBar";

/* ── Vertical fill meter ─────────────────────────────────── */
function VFillMeter({
  icon,
  label,
  value,
  displayVal,
  accent,
  subText,
  barColor,
  pct,
}: {
  icon: React.ReactNode;
  label: string;
  value: string | number;
  displayVal: string;
  accent: string;
  subText: string;
  barColor: string;
  pct: number; // 0-100 for the visual bar height
}) {
  const safePct = Math.min(100, Math.max(0, pct));
  return (
    <div className="flex flex-col items-center gap-1.5">
      {/* Vertical bar */}
      <div className="relative w-8 h-24 rounded-full bg-white/5 border border-white/8 overflow-hidden">
        <div
          className="absolute bottom-0 left-0 right-0 rounded-full transition-all duration-700"
          style={{ height: `${safePct}%`, backgroundColor: barColor, opacity: 0.7 }}
        />
        {/* glow top of bar */}
        <div
          className="absolute left-0 right-0 h-1 rounded-full transition-all duration-700"
          style={{ bottom: `${safePct}%`, backgroundColor: barColor, boxShadow: `0 0 6px 2px ${barColor}55` }}
        />
      </div>
      {/* Icon */}
      <div className="text-muted-foreground">{icon}</div>
      {/* Value */}
      <p className={`text-[13px] font-bold tabular-nums ${accent}`}>{displayVal}</p>
      {/* Label */}
      <p className="text-[8px] text-muted-foreground uppercase font-bold text-center leading-tight max-w-[64px]">{label}</p>
    </div>
  );
}

/* ── Main component ──────────────────────────────────────── */
export default function BusinessImpactSimulationPanel({ data }: { data: BIS }) {
  const [multiplier, setMultiplier] = React.useState(1);
  const conf = data.model_confidence ?? 0.75;

  // Scaled values
  const subs = Math.round(data.projected_subscribers_affected * multiplier);
  const subsK = (subs / 1000).toFixed(1);
  const churn = +(data.churn_risk_delta_pct * multiplier).toFixed(1);
  const slaP  = +(data.sla_penalty_exposure_delta_pct * multiplier).toFixed(1);
  const supp  = +(data.support_escalation_volume_delta_pct * multiplier).toFixed(1);
  const amp   = +(data.operational_risk_amplification * multiplier).toFixed(2);

  // Revenue exposure
  const revRaw = Math.round(230 * data.projected_subscribers_affected * (data.churn_risk_delta_pct / 100) * multiplier * 12);
  const revDisplay = revRaw >= 10_000_000
    ? `₹${(revRaw / 10_000_000).toFixed(2)} Cr`
    : `₹${(revRaw / 100_000).toFixed(1)} L`;

  // Bar fill % (capped at 100 for visual sanity)
  const subsPct  = Math.min(100, (subs / (data.projected_subscribers_affected * 5)) * 100);
  const churnPct = Math.min(100, (churn / (data.churn_risk_delta_pct * 5)) * 100);
  const slaPct   = Math.min(100, (slaP  / (data.sla_penalty_exposure_delta_pct * 5)) * 100);
  const suppPct  = Math.min(100, (supp  / (data.support_escalation_volume_delta_pct * 5)) * 100);
  const ampPct   = Math.min(100, ((amp - 1) / 4) * 100); // normalize: 1× = 0%, 5× = 100%

  const METERS = [
    {
      icon: <Users className="h-3.5 w-3.5 text-violet-400" />,
      label: "Subscriber impact",
      displayVal: `${subsK}K`,
      accent: "text-violet-400",
      barColor: "#a78bfa",
      pct: subsPct,
    },
    {
      icon: <Percent className="h-3.5 w-3.5 text-orange-400" />,
      label: "Churn exposure",
      displayVal: `+${churn}%`,
      accent: "text-orange-400",
      barColor: "#fb923c",
      pct: churnPct,
    },
    {
      icon: <TrendingUp className="h-3.5 w-3.5 text-red-400" />,
      label: "SLA penalty",
      displayVal: `+${slaP}%`,
      accent: "text-red-400",
      barColor: "#f87171",
      pct: slaPct,
    },
    {
      icon: <Headphones className="h-3.5 w-3.5 text-cyan-400" />,
      label: "Support escalation",
      displayVal: `+${supp}%`,
      accent: "text-cyan-400",
      barColor: "#22d3ee",
      pct: suppPct,
    },
    {
      icon: <Gauge className="h-3.5 w-3.5 text-amber-400" />,
      label: "Risk amplification",
      displayVal: `×${amp}`,
      accent: "text-amber-400",
      barColor: "#fbbf24",
      pct: ampPct,
    },
  ];

  return (
    <section className="relative overflow-hidden rounded-2xl border border-violet-500/25 bg-gradient-to-br from-violet-500/10 via-card/90 to-amber-500/5 p-1">
      <div className="absolute top-0 right-0 w-72 h-72 bg-violet-500/10 rounded-full blur-3xl pointer-events-none" />
      <div className="relative rounded-[14px] bg-card/45 backdrop-blur-sm border border-border/35">
        {/* Header */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-violet-500/15 px-4 py-3">
          <div className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-violet-400" />
            <div>
              <h2 className="text-sm font-semibold tracking-tight">Business impact simulation</h2>
              <p className="text-[10px] text-muted-foreground">
                AI-projected operational & financial exposure · {data.horizon_hours}h horizon
              </p>
            </div>
          </div>
          <div className="text-right">
            <p className="text-[9px] uppercase font-bold text-muted-foreground tracking-wide">Model confidence</p>
            <p className="text-sm font-mono font-semibold text-teal-400">{(conf * 100).toFixed(0)}%</p>
          </div>
        </div>

        <div className="p-4 space-y-5">
          {/* Confidence bar */}
          <ConfidenceBar value={conf} size="md" />

          {/* Slider */}
          <div className="rounded-xl border border-violet-500/20 bg-violet-500/5 px-3 py-3 space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-[10px] font-bold uppercase text-violet-400 tracking-wide">
                What-if: event volume multiplier
              </span>
              <span className="text-sm font-black tabular-nums text-violet-300">
                {multiplier.toFixed(1)}×
              </span>
            </div>
            <input
              type="range"
              min="0.5" step="0.1" max="5"
              value={multiplier}
              onChange={(e) => setMultiplier(parseFloat(e.target.value))}
              className="w-full accent-violet-500"
            />
            <div className="flex justify-between text-[8px] text-muted-foreground">
              <span>0.5× best case</span>
              <span className="text-violet-400 font-semibold">1× current</span>
              <span>5× worst case</span>
            </div>
            {multiplier > 2 && (
              <p className="text-[10px] text-red-400/90 font-semibold animate-pulse">
                ⚠ At {multiplier.toFixed(1)}× load, projected exposure exceeds normal operational thresholds.
              </p>
            )}
          </div>

          {/* Vertical fill meters */}
          <div className="flex items-end justify-around gap-2 py-2">
            {METERS.map((m) => (
              <VFillMeter
                key={m.label}
                icon={m.icon}
                label={m.label}
                value={m.displayVal}
                displayVal={m.displayVal}
                accent={m.accent}
                subText=""
                barColor={m.barColor}
                pct={m.pct}
              />
            ))}
          </div>

          {/* Revenue highlight */}
          <div className="rounded-xl border border-emerald-500/25 bg-emerald-500/5 px-3 py-3 flex items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <IndianRupee className="h-5 w-5 text-emerald-400 shrink-0" />
              <div>
                <p className="text-[9px] font-bold uppercase text-muted-foreground tracking-wide">Projected revenue exposure (INR)</p>
                <p className="text-[10px] text-muted-foreground">
                  Churn delta × subs × ₹230 ARPU · {data.horizon_hours}h
                </p>
              </div>
            </div>
            <p className="text-2xl font-bold tabular-nums text-emerald-400 shrink-0">{revDisplay}</p>
          </div>

          {/* Narrative */}
          <div className="rounded-lg border border-violet-500/20 bg-violet-500/5 px-3 py-2.5">
            <p className="text-[11px] leading-relaxed text-foreground/90">{data.narrative}</p>
          </div>
        </div>
      </div>
    </section>
  );
}
