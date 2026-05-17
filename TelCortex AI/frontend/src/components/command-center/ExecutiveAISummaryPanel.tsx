"use client";

import { Briefcase, Target, TrendingUp, Shield, Compass } from "lucide-react";
import type { ExecutiveAISummary } from "@/lib/command-center-types";

/* ── Quadrant config ─────────────────────────────────────── */
const QUADS = [
  {
    key: "posture" as const,
    label: "Operational posture",
    Icon: Shield,
    iconBg: "bg-teal-500/12 border-teal-500/25",
    iconColor: "text-teal-400",
    border: "border-teal-500/20",
    bg: "bg-teal-500/5",
    dot: "bg-teal-400",
  },
  {
    key: "risk" as const,
    label: "Business risk outlook",
    Icon: TrendingUp,
    iconBg: "bg-orange-500/12 border-orange-500/25",
    iconColor: "text-orange-400",
    border: "border-orange-500/20",
    bg: "bg-orange-500/5",
    dot: "bg-orange-400",
  },
  {
    key: "attention" as const,
    label: "Executive attention",
    Icon: Target,
    iconBg: "bg-violet-500/12 border-violet-500/25",
    iconColor: "text-violet-400",
    border: "border-violet-500/20",
    bg: "bg-violet-500/5",
    dot: "bg-violet-400",
  },
  {
    key: "outlook" as const,
    label: "Stabilization outlook",
    Icon: Compass,
    iconBg: "bg-emerald-500/12 border-emerald-500/25",
    iconColor: "text-emerald-400",
    border: "border-emerald-500/20",
    bg: "bg-emerald-500/5",
    dot: "bg-emerald-400",
  },
];

/* ── Shorten long text to a few bullet points ────────────── */
function toBullets(text: string | undefined): string[] {
  if (!text) return [];
  // Split on common sentence separators and return max 2 bullets
  const parts = text
    .split(/[.;]/)
    .map((s) => s.trim())
    .filter((s) => s.length > 10);
  return parts.slice(0, 2);
}

/* ── Quadrant card ───────────────────────────────────────── */
function Quad({
  label,
  Icon,
  iconBg,
  iconColor,
  border,
  bg,
  dot,
  bullets,
}: {
  label: string;
  Icon: typeof Shield;
  iconBg: string;
  iconColor: string;
  border: string;
  bg: string;
  dot: string;
  bullets: string[];
}) {
  return (
    <div className={`rounded-xl border ${border} ${bg} p-3 flex flex-col gap-2 min-h-[130px]`}>
      {/* Icon + label header */}
      <div className="flex items-center gap-2">
        <div className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border ${iconBg}`}>
          <Icon className={`h-4 w-4 ${iconColor}`} />
        </div>
        <p className={`text-[10px] font-black uppercase tracking-wider ${iconColor}`}>{label}</p>
      </div>

      {/* Bullet points */}
      <ul className="space-y-1.5 flex-1">
        {bullets.length === 0 ? (
          <li className="text-[11px] text-muted-foreground italic">Synthesizing…</li>
        ) : (
          bullets.map((b, i) => (
            <li key={i} className="flex gap-2 text-[11px] text-foreground/90 leading-snug">
              <span className={`mt-1 h-1.5 w-1.5 rounded-full ${dot} shrink-0`} />
              {b}
            </li>
          ))
        )}
      </ul>
    </div>
  );
}

/* ── Main component ──────────────────────────────────────── */
export default function ExecutiveAISummaryPanel({ summary }: { summary: ExecutiveAISummary }) {
  const content: Record<"posture" | "risk" | "attention" | "outlook", string[]> = {
    posture:   toBullets(summary.operational_posture),
    risk:      toBullets(summary.business_risk_outlook),
    attention: summary.executive_attention_areas?.slice(0, 2) ?? [],
    outlook:   toBullets(summary.stabilization_outlook),
  };

  return (
    <section className="relative overflow-hidden rounded-2xl border border-amber-500/20 bg-gradient-to-b from-amber-500/6 via-card/90 to-card/40 p-1">
      <div className="absolute -right-12 top-0 h-40 w-40 rounded-full bg-amber-500/10 blur-2xl pointer-events-none" />
      <div className="relative rounded-[14px] border border-border/35 bg-card/30 backdrop-blur-sm">
        {/* Header */}
        <div className="flex items-center gap-2 border-b border-amber-500/15 px-4 py-3">
          <Briefcase className="h-4 w-4 text-amber-400" />
          <div>
            <h2 className="text-sm font-semibold tracking-tight">Executive AI briefing</h2>
            <p className="text-[10px] text-muted-foreground">Leadership narrative · multi-agent synthesis</p>
          </div>
        </div>

        <div className="p-4 space-y-4">
          {/* Headline banner */}
          <div className="rounded-lg border border-amber-500/20 bg-amber-500/8 px-3 py-2.5">
            <p className="text-[13px] font-semibold text-foreground/95 leading-snug">
              {summary.headline ||
                "Multi-agent orchestration synthesizing executive narrative from live assurance streams."}
            </p>
          </div>

          {/* 2 × 2 quadrant grid */}
          <div className="grid grid-cols-2 gap-2.5">
            {QUADS.map((q) => (
              <Quad
                key={q.key}
                label={q.label}
                Icon={q.Icon}
                iconBg={q.iconBg}
                iconColor={q.iconColor}
                border={q.border}
                bg={q.bg}
                dot={q.dot}
                bullets={content[q.key]}
              />
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}
