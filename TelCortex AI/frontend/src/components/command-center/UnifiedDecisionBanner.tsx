"use client";

import { useEffect, useState } from "react";
import { Brain, RefreshCw, Sparkles } from "lucide-react";
import type { UnifiedDecision } from "@/lib/command-center-types";
import { ORCH_AGENT_SHORT } from "./orchestration-labels";
import ProvenanceTrigger from "./ProvenanceTrigger";

export default function UnifiedDecisionBanner({ decision }: { decision: UnifiedDecision }) {
  const [secsAgo, setSecsAgo] = useState(0);

  // Reset counter whenever the decision statement changes (i.e. data refreshed)
  useEffect(() => {
    setSecsAgo(0);
    const t = setInterval(() => setSecsAgo((s) => s + 1), 1000);
    return () => clearInterval(t);
  }, [decision.statement]);

  const refreshLabel =
    secsAgo < 5
      ? "just now"
      : secsAgo < 60
      ? `${secsAgo}s ago`
      : `${Math.floor(secsAgo / 60)}m ${secsAgo % 60}s ago`;

  return (
    <div className="rounded-xl border border-teal-500/20 border-l-4 border-l-teal-500/70 bg-gradient-to-r from-teal-500/8 via-card/50 to-transparent px-4 py-3">
      <div className="flex flex-wrap items-start gap-3">
        <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-teal-500/30 bg-teal-500/10">
          <Brain className="h-4 w-4 text-teal-400" strokeWidth={1.5} />
        </div>
        <div className="flex-1 min-w-0">
          <div className="flex flex-wrap items-center gap-2 mb-1">
            <Sparkles className="h-3.5 w-3.5 text-violet-400" />
            <span className="text-[10px] font-bold uppercase tracking-wider text-muted-foreground flex items-center gap-0.5">
              Unified AI operational decision
              <ProvenanceTrigger id="coordination.unified_consensus" size="xs" />
            </span>
            <span className="text-[9px] rounded border border-violet-500/25 bg-violet-500/10 px-1.5 py-0 text-violet-300">
              {decision.synthesis_stage}
            </span>
            <span className="ml-auto flex items-center gap-1 text-[9px] text-muted-foreground/60">
              <RefreshCw className="h-2.5 w-2.5" />
              {refreshLabel}
            </span>
          </div>
          <p className="text-[13px] leading-relaxed text-foreground/95 font-medium">{decision.statement}</p>
          {decision.leading_agents?.length > 0 && (
            <div className="mt-2 flex flex-wrap gap-1">
              {decision.leading_agents.map((id) => (
                <span
                  key={id}
                  className="text-[9px] font-mono rounded border border-border/40 bg-muted/20 px-1.5 py-0.5 text-muted-foreground"
                >
                  Lead: {ORCH_AGENT_SHORT[id] ?? id}
                </span>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
