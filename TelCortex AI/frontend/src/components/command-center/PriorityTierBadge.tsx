"use client";

import { cn } from "@/lib/utils";

const STYLES: Record<string, string> = {
  P1: "bg-red-500/20 text-red-300 border-red-500/40 shadow-[0_0_12px_rgba(239,68,68,0.15)]",
  P2: "bg-orange-500/18 text-orange-300 border-orange-500/35",
  P3: "bg-amber-500/15 text-amber-200 border-amber-500/30",
  P4: "bg-slate-500/15 text-slate-300 border-slate-500/30",
};

export default function PriorityTierBadge({
  tier,
  className,
}: {
  tier: string;
  className?: string;
}) {
  const t = tier?.toUpperCase() || "P4";
  const cls = STYLES[t] ?? STYLES.P4;
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-md border px-2 py-0.5 text-[10px] font-bold tracking-wide",
        cls,
        className
      )}
    >
      {t} {t === "P1" ? "Critical" : t === "P2" ? "High" : t === "P3" ? "Medium" : "Low"}
    </span>
  );
}
