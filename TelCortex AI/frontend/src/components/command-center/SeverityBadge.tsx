"use client";

const STYLES: Record<string, string> = {
  critical: "bg-red-500/15 text-red-400 border-red-500/35",
  healthy: "bg-emerald-500/12 text-emerald-400 border-emerald-500/30",
  warning: "bg-amber-500/12 text-amber-400 border-amber-500/30",
  high: "bg-orange-500/15 text-orange-400 border-orange-500/35",
  medium: "bg-amber-500/12 text-amber-400 border-amber-500/30",
  low: "bg-emerald-500/12 text-emerald-400 border-emerald-500/30",
  correlation: "bg-violet-500/12 text-violet-300 border-violet-500/30",
  executive: "bg-rose-500/12 text-rose-300 border-rose-500/30",
  network_metric: "bg-cyan-500/12 text-cyan-300 border-cyan-500/30",
};

export default function SeverityBadge({
  severity,
  className = "",
}: {
  severity: string;
  className?: string;
}) {
  const key = severity.toLowerCase();
  const cls = STYLES[key] ?? "bg-muted/50 text-muted-foreground border-border/50";
  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${cls} ${className}`}
    >
      {severity}
    </span>
  );
}
