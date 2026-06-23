"use client";

import { Cpu, Radio } from "lucide-react";
import type { OrchestrationMeta, OrchestrationAgent } from "@/lib/command-center-types";
import { ORCH_AGENT_SHORT } from "./orchestration-labels";
import { cn } from "@/lib/utils";
import ProvenanceTrigger from "./ProvenanceTrigger";

export default function OrchestrationStatusStrip({
  meta,
  agents,
}: {
  meta: OrchestrationMeta;
  agents: OrchestrationAgent[];
}) {
  const stage = meta.synthesis_stage === "converged" ? "Consensus converged" : "Synthesis in progress";
  const byId = Object.fromEntries(agents.map((a) => [a.id, a]));

  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border/45 bg-card/35 px-4 py-2.5 text-[11px]">
      <div className="flex items-center gap-2 text-muted-foreground">
        <Cpu className="h-3.5 w-3.5 text-teal-400 shrink-0" />
        <span>
          <span className="font-semibold text-foreground/90">{meta.active_agent_count}</span> of{" "}
          {meta.total_agents} agents contributing
          <ProvenanceTrigger id="coordination.active_agents" size="xs" className="inline-flex align-middle ml-0.5" />
          {" · "}
          <span className="text-teal-400/90">{meta.collaboration_pathways}</span> collaboration pathways
          <ProvenanceTrigger id="coordination.collaboration_pathways" size="xs" className="inline-flex align-middle ml-0.5" />
        </span>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <span className="inline-flex items-center gap-1 rounded-full border border-teal-500/25 bg-teal-500/5 px-2 py-0.5 text-[10px] font-medium text-teal-400/95">
          <Radio className="h-3 w-3 animate-pulse" />
          {stage}
        </span>
        <div className="flex items-center gap-1">
          {meta.pulse_agent_ids.map((id) => (
            <span
              key={id}
              className={cn(
                "rounded-md border px-1.5 py-0.5 text-[9px] font-semibold uppercase tracking-wide",
                byId[id]?.escalation_active
                  ? "border-amber-500/35 bg-amber-500/10 text-amber-400"
                  : "border-border/50 bg-muted/20 text-muted-foreground"
              )}
            >
              <span className="inline-block h-1.5 w-1.5 rounded-full bg-emerald-400/90 mr-1 align-middle animate-pulse" />
              {ORCH_AGENT_SHORT[id] ?? id}
            </span>
          ))}
        </div>
      </div>
    </div>
  );
}
