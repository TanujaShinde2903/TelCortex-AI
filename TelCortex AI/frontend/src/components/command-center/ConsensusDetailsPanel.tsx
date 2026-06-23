"use client";

import { useState } from "react";
import { ChevronDown, GitBranch, Users, Target, CheckCircle2 } from "lucide-react";
import type { ConsensusDetails } from "@/lib/command-center-types";
import ProvenanceTrigger from "./ProvenanceTrigger";
import { cn } from "@/lib/utils";

function VoteBadge({ vote }: { vote: string }) {
  const isEscalate = vote === "Escalate";
  return (
    <span
      className={cn(
        "inline-flex rounded-md border px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide",
        isEscalate
          ? "border-orange-500/35 bg-orange-500/10 text-orange-300"
          : "border-teal-500/30 bg-teal-500/10 text-teal-300",
      )}
    >
      {vote}
    </span>
  );
}

function DecisionBadge({ decision }: { decision: string }) {
  const isEscalate = decision === "Escalate";
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-lg border px-3 py-1 text-sm font-bold",
        isEscalate
          ? "border-orange-500/40 bg-orange-500/15 text-orange-300"
          : "border-teal-500/35 bg-teal-500/10 text-teal-300",
      )}
    >
      <Target className="h-3.5 w-3.5" />
      {decision}
    </span>
  );
}

export default function ConsensusDetailsPanel({
  details,
}: {
  details: ConsensusDetails;
}) {
  const [expanded, setExpanded] = useState(true);

  return (
    <section className="glass rounded-xl border border-border/50 overflow-hidden">
      <button
        type="button"
        onClick={() => setExpanded((v) => !v)}
        className="w-full flex items-center justify-between gap-3 border-b border-border/40 px-4 py-3 bg-card/40 hover:bg-card/55 transition-colors text-left"
        aria-expanded={expanded}
      >
        <div className="flex items-center gap-2 min-w-0">
          <GitBranch className="h-4 w-4 text-violet-400 shrink-0" />
          <div>
            <h2 className="text-sm font-semibold">Consensus details</h2>
            <p className="text-[10px] text-muted-foreground">
              Agent escalation votes from live orchestration
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2 shrink-0">
          <div className="text-right">
            <p className="text-[9px] uppercase font-bold text-muted-foreground tracking-wide flex items-center justify-end gap-0.5">
              Consensus
              <ProvenanceTrigger id="coordination.agreement_strength" size="xs" />
            </p>
            <p className="text-lg font-bold tabular-nums text-teal-400">
              {details.consensus_pct.toFixed(0)}%
            </p>
          </div>
          <ChevronDown
            className={cn(
              "h-4 w-4 text-muted-foreground transition-transform duration-200",
              expanded && "rotate-180",
            )}
          />
        </div>
      </button>

      {expanded && (
        <div className="p-4 space-y-4 animate-fade-up">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
            <div className="rounded-lg border border-border/35 bg-card/20 px-3 py-2.5">
              <p className="text-[9px] uppercase font-bold text-muted-foreground tracking-wide">
                Consensus
              </p>
              <p className="text-xl font-bold tabular-nums text-teal-400 mt-0.5">
                {details.consensus_pct.toFixed(1)}%
              </p>
              <p className="text-[9px] text-muted-foreground mt-0.5">Agreement strength</p>
            </div>
            <div className="rounded-lg border border-border/35 bg-card/20 px-3 py-2.5">
              <p className="text-[9px] uppercase font-bold text-muted-foreground tracking-wide flex items-center gap-0.5">
                <Users className="h-3 w-3" />
                Agents agreeing
              </p>
              <p className="text-xl font-bold tabular-nums text-foreground mt-0.5">
                {details.agents_agreeing}
              </p>
            </div>
            <div className="rounded-lg border border-border/35 bg-card/20 px-3 py-2.5">
              <p className="text-[9px] uppercase font-bold text-muted-foreground tracking-wide">
                Agents total
              </p>
              <p className="text-xl font-bold tabular-nums text-foreground mt-0.5">
                {details.agents_total}
              </p>
            </div>
            <div className="rounded-lg border border-border/35 bg-card/20 px-3 py-2.5">
              <p className="text-[9px] uppercase font-bold text-muted-foreground tracking-wide">
                Decision
              </p>
              <div className="mt-1">
                <DecisionBadge decision={details.decision} />
              </div>
            </div>
          </div>

          <div className="rounded-xl border border-violet-500/20 bg-violet-500/5 px-3 py-3">
            <div className="flex items-center justify-between gap-2 mb-3">
              <p className="text-[9px] font-bold uppercase tracking-wide text-violet-400/90">
                Agent votes
              </p>
              <p className="text-[9px] text-muted-foreground">
                Unified confidence {details.unified_confidence_pct.toFixed(0)}%
                {details.confidence_spread != null && (
                  <> · spread ?={details.confidence_spread.toFixed(3)}</>
                )}
              </p>
            </div>
            <ul className="space-y-1.5">
              {details.agent_votes.map((vote) => {
                const agrees = vote.vote === details.decision;
                return (
                  <li
                    key={vote.agent_id}
                    className={cn(
                      "flex items-center justify-between gap-3 rounded-lg border px-3 py-2",
                      agrees
                        ? "border-teal-500/20 bg-teal-500/5"
                        : "border-border/30 bg-card/15",
                    )}
                  >
                    <div className="flex items-center gap-2 min-w-0">
                      {agrees && (
                        <CheckCircle2 className="h-3.5 w-3.5 text-teal-400 shrink-0" />
                      )}
                      <div className="min-w-0">
                        <p className="text-[12px] font-semibold text-foreground/95 truncate">
                          {vote.agent_name}
                        </p>
                        {!vote.contributing && (
                          <p className="text-[9px] text-muted-foreground">Idle · not contributing</p>
                        )}
                      </div>
                    </div>
                    <VoteBadge vote={vote.vote} />
                  </li>
                );
              })}
            </ul>
          </div>
        </div>
      )}
    </section>
  );
}
