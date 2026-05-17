"use client";

const STEPS = [
  { n: 1, label: "Detect" },
  { n: 2, label: "Forecast" },
  { n: 3, label: "Coordinate" },
  { n: 4, label: "Impact" },
  { n: 5, label: "Recover" },
  { n: 6, label: "Copilot" },
  { n: 7, label: "Brief" },
];

export default function IntelligenceLifecycleRail() {
  return (
    <div className="rounded-xl border border-border/40 bg-card/25 px-3 py-3 md:px-4 overflow-x-auto">
      <p className="text-[9px] font-bold uppercase tracking-wider text-muted-foreground mb-2 md:mb-3">
        Autonomous intelligence lifecycle
      </p>
      <div className="flex items-center gap-0 min-w-max md:min-w-0 md:justify-between">
        {STEPS.map((s, i) => (
          <div key={s.n} className="flex items-center">
            <div className="flex flex-col items-center gap-1 px-1.5 md:px-2">
              <span className="flex h-7 w-7 items-center justify-center rounded-full border border-teal-500/35 bg-teal-500/10 text-[10px] font-mono font-bold text-teal-400 animate-fade-up">
                {s.n}
              </span>
              <span className="text-[9px] font-semibold text-muted-foreground whitespace-nowrap">{s.label}</span>
            </div>
            {i < STEPS.length - 1 && (
              <div className="hidden sm:block w-4 md:w-8 h-px bg-gradient-to-r from-teal-500/25 to-transparent mx-0.5 shrink-0" />
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
