"use client";

import { useState } from "react";
import { ChevronDown, Layers, ShieldAlert } from "lucide-react";
import type { ContributingDomain, ExecutiveRisk } from "@/lib/command-center-types";
import ProvenanceTrigger from "./ProvenanceTrigger";
import { cn } from "@/lib/utils";

const DOMAIN_LABELS: Record<string, string> = {
  fraud: "Fraud Risk",
  tower_failure: "Tower Failure",
  congestion: "Congestion",
  revenue_leakage: "Revenue Leakage",
  churn: "Churn",
};

const DOMAIN_COLORS: Record<string, string> = {
  fraud: "bg-red-500",
  tower_failure: "bg-orange-500",
  congestion: "bg-amber-500",
  revenue_leakage: "bg-violet-500",
  churn: "bg-cyan-500",
};

function domainLabel(domain: string): string {
  return DOMAIN_LABELS[domain] ?? domain.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

function ContributorRow({
  item,
  maxContribution,
}: {
  item: ContributingDomain;
  maxContribution: number;
}) {
  const barPct =
    maxContribution > 0 ? Math.min(100, (item.contribution / maxContribution) * 100) : 0;
  const barColor = DOMAIN_COLORS[item.domain] ?? "bg-teal-500";

  return (
    <div className="rounded-lg border border-border/30 bg-card/20 px-3 py-2.5 space-y-2">
      <div className="flex items-center justify-between gap-2">
        <span className="text-[12px] font-semibold text-foreground/90">{domainLabel(item.domain)}</span>
        <span className="text-[13px] font-bold tabular-nums text-foreground">
          {item.contribution.toFixed(1)}
        </span>
      </div>

      <div className="h-1.5 rounded-full bg-muted/30 overflow-hidden">
        <div
          className={cn("h-full rounded-full transition-all duration-500", barColor)}
          style={{ width: `${barPct}%`, opacity: 0.75 }}
        />
      </div>

      <div className="grid grid-cols-3 gap-2 text-[10px]">
        <div>
          <p className="text-muted-foreground uppercase font-bold tracking-wide">Probability</p>
          <p className="font-mono text-foreground/90 mt-0.5">{(item.probability * 100).toFixed(1)}%</p>
        </div>
        <div>
          <p className="text-muted-foreground uppercase font-bold tracking-wide">Weight</p>
          <p className="font-mono text-foreground/90 mt-0.5">{(item.weight * 100).toFixed(0)}%</p>
        </div>
        <div>
          <p className="text-muted-foreground uppercase font-bold tracking-wide">Contribution</p>
          <p className="font-mono text-teal-400 mt-0.5">{item.contribution.toFixed(1)}</p>
        </div>
      </div>

      <p className="text-[9px] text-muted-foreground/80 font-mono">
        {item.contribution.toFixed(1)} = {(item.probability * 100).toFixed(1)}% × {(item.weight * 100).toFixed(0)}%
      </p>
    </div>
  );
}

export default function ExecutiveRiskBreakdown({ risk }: { risk: ExecutiveRisk }) {
  const [expanded, setExpanded] = useState(false);
  const contributors = risk.contributing_domains ?? [];
  const score = risk.operational_risk_score;
  const totalFromDomains = contributors.reduce((sum, d) => sum + d.contribution, 0);
  const maxContribution = Math.max(...contributors.map((d) => d.contribution), 0);

  const scoreColor =
    score >= 70 ? "text-red-400" : score >= 45 ? "text-amber-400" : "text-emerald-400";

  return (
    <section className="glass rounded-xl border border-border/50 overflow-hidden">
      <button
        type="button"
        onClick={() => setExpanded((v) => !v)}
        className="w-full flex items-center justify-between gap-3 border-b border-border/40 px-4 py-3 bg-card/40 hover:bg-card/55 transition-colors text-left"
        aria-expanded={expanded}
      >
        <div className="flex items-center gap-2 min-w-0">
          <Layers className="h-4 w-4 text-teal-400 shrink-0" />
          <div className="min-w-0">
            <h2 className="text-sm font-semibold">Executive risk breakdown</h2>
            <p className="text-[10px] text-muted-foreground truncate">
              Weighted domain contributions from prediction_service
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2 shrink-0">
          <div className="text-right">
            <p className="text-[9px] uppercase font-bold text-muted-foreground tracking-wide">
              Executive Risk
            </p>
            <p className={cn("text-lg font-bold tabular-nums", scoreColor)}>{score}</p>
          </div>
          <ProvenanceTrigger id="detection.operational_risk_score" />
          <ChevronDown
            className={cn(
              "h-4 w-4 text-muted-foreground transition-transform duration-200",
              expanded && "rotate-180",
            )}
          />
        </div>
      </button>

      {expanded && (
        <div className="p-4 space-y-3 animate-fade-up">
          {contributors.length === 0 ? (
            <p className="text-sm text-muted-foreground text-center py-4">
              No contributing domain data available.
            </p>
          ) : (
            <>
              <div className="flex items-center gap-2 text-[10px] text-muted-foreground">
                <ShieldAlert className="h-3.5 w-3.5" />
                <span>
                  Score = ? (domain probability × weight × 100), capped at 100
                </span>
              </div>

              <div className="space-y-2">
                <p className="text-[9px] font-bold uppercase tracking-wide text-muted-foreground">
                  Contributors
                </p>
                {contributors.map((item) => (
                  <ContributorRow
                    key={item.domain}
                    item={item}
                    maxContribution={maxContribution}
                  />
                ))}
              </div>

              <div className="rounded-lg border border-teal-500/25 bg-teal-500/5 px-3 py-2.5 flex items-center justify-between">
                <span className="text-[11px] font-semibold text-foreground/90">Total</span>
                <div className="text-right">
                  <span className="text-lg font-bold tabular-nums text-teal-400">
                    {totalFromDomains.toFixed(1)}
                  </span>
                  {Math.abs(totalFromDomains - score) > 0.05 && (
                    <p className="text-[9px] text-muted-foreground">
                      displayed score {score} (rounded / capped)
                    </p>
                  )}
                  {Math.abs(totalFromDomains - score) <= 0.05 && (
                    <p className="text-[9px] text-muted-foreground">= {score}</p>
                  )}
                </div>
              </div>
            </>
          )}
        </div>
      )}
    </section>
  );
}
