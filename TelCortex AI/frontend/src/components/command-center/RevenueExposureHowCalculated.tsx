"use client";

import { useState } from "react";
import { ChevronDown, Calculator, AlertTriangle, IndianRupee } from "lucide-react";
import type { RevenueExposureEstimate } from "@/lib/command-center-types";
import { cn } from "@/lib/utils";

function InputRow({ label, value, suffix }: { label: string; value: string; suffix?: string }) {
  return (
    <div className="flex items-center justify-between gap-3 py-1.5 border-b border-border/20 last:border-0">
      <span className="text-[11px] text-muted-foreground">{label}</span>
      <span className="text-[11px] font-mono font-semibold text-foreground/90 tabular-nums">
        {value}
        {suffix && <span className="text-muted-foreground font-normal ml-1">{suffix}</span>}
      </span>
    </div>
  );
}

export default function RevenueExposureHowCalculated({
  estimate,
  headlineValue,
  className,
  defaultOpen = false,
}: {
  estimate: RevenueExposureEstimate;
  headlineValue?: string;
  className?: string;
  defaultOpen?: boolean;
}) {
  const [open, setOpen] = useState(defaultOpen);
  const { inputs } = estimate;
  const display = headlineValue ?? estimate.display_inr;

  const substitution =
    `${inputs.affected_subscribers.toLocaleString("en-IN")} × ?${inputs.arpu_inr_monthly_estimate} ` +
    `× ${inputs.churn_exposure_pct}% × ${inputs.annualization_months} mo`;

  return (
    <div className={cn("rounded-xl border border-emerald-500/25 bg-emerald-500/5", className)}>
      <div className="px-3 py-3 flex items-center justify-between gap-3">
        <div className="flex items-center gap-2 min-w-0">
          <IndianRupee className="h-5 w-5 text-emerald-400 shrink-0" />
          <div className="min-w-0">
            <p className="text-[9px] font-bold uppercase text-muted-foreground tracking-wide">
              {estimate.label}
              <span className="ml-1.5 text-amber-400/90 normal-case">(estimate)</span>
            </p>
            <p className="text-2xl font-bold tabular-nums text-emerald-400">{display}</p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          className="inline-flex items-center gap-1 rounded-md border border-cyan-500/30 bg-cyan-500/10 px-2 py-1 text-[10px] font-semibold text-cyan-300 hover:bg-cyan-500/20 transition-colors shrink-0"
          aria-expanded={open}
        >
          <Calculator className="h-3 w-3" />
          How Calculated?
          <ChevronDown className={cn("h-3 w-3 transition-transform", open && "rotate-180")} />
        </button>
      </div>

      {open && (
        <div className="border-t border-emerald-500/15 px-3 py-3 space-y-3 animate-fade-up">
          <div className="rounded-lg border border-border/30 bg-card/20 px-3 py-2">
            <p className="text-[9px] font-bold uppercase tracking-wide text-muted-foreground mb-2">
              Calculation inputs <span className="text-amber-400/80">(all estimates)</span>
            </p>
            <InputRow
              label="Affected subscribers (est.)"
              value={inputs.affected_subscribers.toLocaleString("en-IN")}
            />
            <InputRow
              label="ARPU (monthly est.)"
              value={`?${inputs.arpu_inr_monthly_estimate.toLocaleString("en-IN")}`}
            />
            <InputRow
              label="Churn exposure (est.)"
              value={`${inputs.churn_exposure_pct}%`}
            />
            <InputRow
              label="Projection window"
              value={`${inputs.projection_window_hours}`}
              suffix="hours"
            />
            {inputs.event_volume_multiplier !== 1 && (
              <InputRow
                label="Event volume multiplier (est.)"
                value={`${inputs.event_volume_multiplier}×`}
              />
            )}
            <InputRow
              label="Annualization"
              value={`${inputs.annualization_months}`}
              suffix="months"
            />
          </div>

          <div className="rounded-lg border border-violet-500/20 bg-violet-500/5 px-3 py-2.5">
            <p className="text-[9px] font-bold uppercase tracking-wide text-violet-400/90 mb-1">
              Formula
            </p>
            <p className="text-[12px] font-medium text-foreground/90">{estimate.formula_short}</p>
            <p className="text-[10px] font-mono text-muted-foreground mt-2">{substitution}</p>
            <p className="text-[10px] text-teal-400/90 mt-1 font-mono">= {estimate.display_inr}</p>
          </div>

          <div className="flex items-start gap-2 rounded-lg border border-amber-500/25 bg-amber-500/8 px-2.5 py-2">
            <AlertTriangle className="h-3.5 w-3.5 text-amber-400 shrink-0 mt-0.5" />
            <p className="text-[10px] text-amber-200/90 leading-relaxed">{estimate.disclaimer}</p>
          </div>
        </div>
      )}
    </div>
  );
}
