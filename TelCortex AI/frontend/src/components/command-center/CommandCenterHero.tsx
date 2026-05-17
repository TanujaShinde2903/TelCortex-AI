"use client";

import { BrainCircuit, Radio } from "lucide-react";

export default function CommandCenterHero({ generatedAt }: { generatedAt: string | null }) {
  const formatted = generatedAt
    ? new Date(generatedAt.replace(/Z$/, "")).toLocaleString(undefined, {
        dateStyle: "medium",
        timeStyle: "short",
      })
    : "—";

  return (
    <div className="relative overflow-hidden rounded-2xl border border-teal-500/20 bg-gradient-to-br from-teal-500/10 via-card/80 to-blue-500/5 p-5 md:p-6 command-center-glow animate-fade-up">
      <div className="absolute -right-16 -top-16 h-48 w-48 rounded-full bg-teal-500/10 blur-3xl pointer-events-none" />
      <div className="absolute -bottom-20 -left-10 h-40 w-40 rounded-full bg-blue-500/10 blur-3xl pointer-events-none" />

      <div className="relative flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
        <div className="flex items-start gap-4">
          <div className="relative flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl border border-teal-500/40 bg-teal-500/10">
            <BrainCircuit className="h-7 w-7 text-teal-400" strokeWidth={1.5} />
            <span className="absolute inset-0 rounded-2xl border border-teal-400/30 animate-ai-pulse pointer-events-none" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-xl md:text-2xl font-bold tracking-tight">AI Command Center</h1>
              <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5 text-[10px] font-semibold text-emerald-400">
                <Radio className="h-3 w-3 animate-pulse" />
                Live orchestration
              </span>
            </div>
            <p className="mt-1.5 max-w-2xl text-sm text-muted-foreground leading-relaxed">
              Unified intelligence across fraud, RAN anomaly, QoS, churn, revenue assurance, SLA, and
              incident streams — prioritized for autonomous operations and executive review.
            </p>
          </div>
        </div>
        <div className="glass rounded-xl px-4 py-3 text-right shrink-0 border border-border/50">
          <p className="text-[10px] uppercase tracking-wider text-muted-foreground font-semibold">Last synthesis</p>
          <p className="text-sm font-mono text-foreground mt-0.5">{formatted}</p>
        </div>
      </div>
    </div>
  );
}
