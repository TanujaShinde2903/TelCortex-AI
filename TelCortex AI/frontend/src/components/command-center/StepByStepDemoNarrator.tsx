"use client";

import { useState } from "react";
import { ChevronLeft, ChevronRight, X, Clapperboard } from "lucide-react";

const STEPS = [
  {
    label: "Step 1 of 6 — Live data ingestion",
    headline: "CDR stream active",
    body: "220 synthetic Call Detail Records are being processed. The orchestrator is routing each record to the correct specialist agent based on anomaly signature.",
    stat: null,
  },
  {
    label: "Step 2 of 6 — Fraud agent fires",
    headline: "IRSF detected on MSISDN 9820XXXXXX",
    body: "The fraud agent identified a burst of 14 calls to +252 (Somalia) prefix in 38 minutes — a classic International Revenue Share Fraud pattern.",
    stat: { label: "Revenue at risk", value: "₹18,400" },
  },
  {
    label: "Step 3 of 6 — Network anomaly",
    headline: "Tower MUM-BKC-07 degraded",
    body: "Packet loss crossed 8.2% (threshold: 5%). The network agent auto-escalated to P2 and generated a 4-step RCA runbook.",
    stat: { label: "Impacted subscribers", value: "~4,200" },
  },
  {
    label: "Step 4 of 6 — Churn prediction",
    headline: "89 high-risk subscribers flagged",
    body: "Churn agent cross-referenced the network degradation zone with complaint history. 89 subscribers scoring above 70 received AI-generated retention offers.",
    stat: { label: "ARPU at risk", value: "₹2.05 L/yr" },
  },
  {
    label: "Step 5 of 6 — Revenue leakage",
    headline: "Billing delta found: 8 records",
    body: "Revenue agent found 8 CDR records where billed duration exceeded actual by more than 5 seconds. Systematic flag raised — fix complexity: LOW.",
    stat: { label: "Monthly leakage", value: "₹34,000" },
  },
  {
    label: "Step 6 of 6 — Executive summary",
    headline: "AI command center synthesis complete",
    body: "All agents converged. Unified decision confidence: 84%. Export the operational briefing using the Download button above, or ask the Executive Copilot for a boardroom-ready summary.",
    stat: { label: "Total revenue protected", value: "₹52,400" },
  },
];

export default function StepByStepDemoNarrator() {
  const [step, setStep] = useState(0);
  const [visible, setVisible] = useState(true);
  const s = STEPS[step];

  if (!visible) {
    return (
      <button
        onClick={() => setVisible(true)}
        className="inline-flex items-center gap-1.5 text-[11px] text-amber-400 hover:text-amber-300 border border-amber-500/30 rounded-full px-3 py-1 bg-amber-500/5"
      >
        <Clapperboard className="h-3 w-3" />
        Show demo narrator
      </button>
    );
  }

  return (
    <div className="rounded-xl border border-amber-500/30 bg-amber-500/5 px-4 py-3 space-y-2 animate-fade-up">
      <div className="flex items-center justify-between gap-2">
        <span className="text-[10px] font-bold uppercase tracking-wide text-amber-400">
          {s.label}
        </span>
        <button
          onClick={() => setVisible(false)}
          className="text-muted-foreground hover:text-foreground"
        >
          <X className="h-3.5 w-3.5" />
        </button>
      </div>

      <p className="text-sm font-semibold text-foreground">{s.headline}</p>
      <p className="text-[12px] text-muted-foreground leading-relaxed">{s.body}</p>

      {s.stat && (
        <div className="inline-flex items-center gap-2 rounded-lg border border-emerald-500/30 bg-emerald-500/5 px-3 py-1.5">
          <span className="text-[10px] text-muted-foreground uppercase font-bold">
            {s.stat.label}:
          </span>
          <span className="text-sm font-bold text-emerald-400 tabular-nums">
            {s.stat.value}
          </span>
        </div>
      )}

      <div className="flex items-center gap-2 pt-1">
        <button
          onClick={() => setStep(Math.max(0, step - 1))}
          disabled={step === 0}
          className="inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground disabled:opacity-30 border border-border/50 rounded-md px-2 py-1"
        >
          <ChevronLeft className="h-3.5 w-3.5" />
          Prev
        </button>

        <div className="flex gap-1">
          {STEPS.map((_, i) => (
            <div
              key={i}
              className={`w-1.5 h-1.5 rounded-full transition-colors ${
                i === step ? "bg-amber-400" : "bg-muted/50"
              }`}
            />
          ))}
        </div>

        <button
          onClick={() => setStep(Math.min(STEPS.length - 1, step + 1))}
          disabled={step === STEPS.length - 1}
          className="inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground disabled:opacity-30 border border-border/50 rounded-md px-2 py-1"
        >
          Next
          <ChevronRight className="h-3.5 w-3.5" />
        </button>
      </div>
    </div>
  );
}
