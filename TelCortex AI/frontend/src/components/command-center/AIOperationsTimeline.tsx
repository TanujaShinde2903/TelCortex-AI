"use client";

import { GitBranch, Radar, Shield, Wrench, CheckCircle2 } from "lucide-react";
import type { TimelineEvent } from "@/lib/command-center-types";
import ConfidenceBar from "./ConfidenceBar";
import ProvenanceTrigger from "./ProvenanceTrigger";

const PHASE_META: Record<
  string,
  { icon: typeof Radar; color: string; ring: string }
> = {
  detection: { icon: Radar, color: "text-cyan-400", ring: "border-cyan-500/40 bg-cyan-500/10" },
  prediction: { icon: GitBranch, color: "text-violet-400", ring: "border-violet-500/40 bg-violet-500/10" },
  mitigation: { icon: Shield, color: "text-amber-400", ring: "border-amber-500/40 bg-amber-500/10" },
  recovery: { icon: Wrench, color: "text-teal-400", ring: "border-teal-500/40 bg-teal-500/10" },
  stabilization: { icon: CheckCircle2, color: "text-emerald-400", ring: "border-emerald-500/40 bg-emerald-500/10" },
};

function formatTs(iso: string) {
  try {
    const d = new Date(iso.replace(/Z$/, ""));
    return d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" });
  } catch {
    return iso;
  }
}

export default function AIOperationsTimeline({ events }: { events: TimelineEvent[] }) {
  return (
    <section className="glass rounded-xl border border-border/50 overflow-hidden flex flex-col min-h-[280px]">
      <div className="flex items-center gap-2 border-b border-border/40 px-4 py-3 bg-card/40">
        <GitBranch className="h-4 w-4 text-cyan-400" />
        <div>
          <h2 className="text-sm font-semibold">Live AI operations timeline</h2>
          <p className="text-[10px] text-muted-foreground">Detection → forecast → mitigation → recovery</p>
        </div>
      </div>
      <div className="flex-1 overflow-y-auto max-h-[420px] p-4">
        {events.length === 0 ? (
          <p className="text-sm text-muted-foreground text-center py-10">No timeline events in this window.</p>
        ) : (
          <ul className="relative space-y-0 pl-2">
            <span className="absolute left-[15px] top-2 bottom-2 w-px bg-gradient-to-b from-cyan-500/40 via-violet-500/30 to-emerald-500/30" />
            {events.map((ev, i) => {
              const meta = PHASE_META[ev.phase] ?? PHASE_META.detection;
              const Icon = meta.icon;
              return (
                <li key={`${ev.ts}-${i}`} className="relative flex gap-3 pb-6 last:pb-0">
                  <div
                    className={`relative z-10 flex h-8 w-8 shrink-0 items-center justify-center rounded-full border ${meta.ring}`}
                  >
                    <Icon className={`h-3.5 w-3.5 ${meta.color}`} />
                  </div>
                  <div className="flex-1 min-w-0 pt-0.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-[11px] font-mono text-teal-400/90">{formatTs(ev.ts)}</span>
                      <span className="text-[9px] uppercase font-bold text-muted-foreground tracking-wide">
                        {ev.phase}
                      </span>
                    </div>
                    <p className="text-[13px] font-semibold text-foreground mt-0.5">{ev.label}</p>
                    <p className="text-[11px] text-muted-foreground leading-snug mt-1">{ev.detail}</p>
                    <div className="mt-2 flex items-center gap-2 max-w-xs">
                      <span className="text-[9px] text-muted-foreground shrink-0">AI conf.</span>
                      <ConfidenceBar value={ev.confidence} />
                      <span className="text-[9px] font-mono text-teal-400/80 shrink-0">
                        {(ev.confidence * 100).toFixed(0)}%
                      </span>
                      <ProvenanceTrigger id={`impact.timeline.${i}`} size="xs" />
                    </div>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </section>
  );
}
