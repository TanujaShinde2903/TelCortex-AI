"use client";

import { Briefcase, Crosshair, TrendingUp, Gauge, ListChecks, Compass } from "lucide-react";
import type { ExecutiveCopilotResponse } from "@/lib/copilot-types";
import ConfidenceBar from "@/components/command-center/ConfidenceBar";

const SECTIONS: {
  key: keyof Pick<
    ExecutiveCopilotResponse,
    | "executive_summary"
    | "root_cause_analysis"
    | "business_impact"
    | "stabilization_outlook"
  >;
  title: string;
  icon: typeof Briefcase;
}[] = [
  { key: "executive_summary", title: "Executive summary", icon: Briefcase },
  { key: "root_cause_analysis", title: "Root cause analysis", icon: Crosshair },
  { key: "business_impact", title: "Business impact", icon: TrendingUp },
  { key: "stabilization_outlook", title: "Stabilization outlook", icon: Compass },
];

export default function CopilotStructuredResponse({ data }: { data: ExecutiveCopilotResponse }) {
  const conf = data.ai_confidence_level ?? 0.75;

  return (
    <div className="space-y-3 animate-fade-up">
      <div className="rounded-xl border border-teal-500/20 bg-teal-500/5 px-3 py-2.5">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
          <div className="flex items-center gap-2 text-[10px] font-bold uppercase tracking-wide text-muted-foreground">
            <Gauge className="h-3.5 w-3.5 text-teal-400" />
            AI confidence level
          </div>
          <span className="text-sm font-mono font-semibold text-teal-400">{(conf * 100).toFixed(0)}%</span>
        </div>
        <ConfidenceBar value={conf} size="md" />
      </div>

      {SECTIONS.map(({ key, title, icon: Icon }) => (
        <div
          key={key}
          className="rounded-xl border border-border/45 bg-card/35 px-4 py-3 shadow-sm"
        >
          <div className="flex items-center gap-2 mb-2">
            <Icon className="h-3.5 w-3.5 text-violet-400 shrink-0" />
            <h3 className="text-[11px] font-bold uppercase tracking-wide text-muted-foreground">{title}</h3>
          </div>
          <p className="text-[13px] leading-relaxed text-foreground/95 whitespace-pre-wrap">{data[key]}</p>
        </div>
      ))}

      <div className="rounded-xl border border-border/45 bg-card/35 px-4 py-3">
        <div className="flex items-center gap-2 mb-2">
          <ListChecks className="h-3.5 w-3.5 text-amber-400/90 shrink-0" />
          <h3 className="text-[11px] font-bold uppercase tracking-wide text-muted-foreground">
            Recommended executive actions
          </h3>
        </div>
        <ul className="space-y-1.5">
          {data.recommended_executive_actions.length === 0 ? (
            <li className="text-[12px] text-muted-foreground">No discrete actions above threshold.</li>
          ) : (
            data.recommended_executive_actions.map((a, i) => (
              <li key={i} className="text-[13px] text-foreground/90 flex gap-2 leading-snug">
                <span className="text-teal-500/80 shrink-0">—</span>
                {a}
              </li>
            ))
          )}
        </ul>
      </div>

      {data.briefing_document && (
        <div className="rounded-xl border border-amber-500/25 bg-amber-500/5 px-4 py-3">
          <h3 className="text-[11px] font-bold uppercase tracking-wide text-amber-400/90 mb-2">
            Boardroom briefing document
          </h3>
          <pre className="text-[11px] leading-relaxed text-foreground/85 whitespace-pre-wrap font-sans">
            {data.briefing_document}
          </pre>
        </div>
      )}
    </div>
  );
}
