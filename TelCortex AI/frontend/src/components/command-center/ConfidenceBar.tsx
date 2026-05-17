"use client";

import { cn } from "@/lib/utils";

export default function ConfidenceBar({
  value,
  className,
  size = "sm",
}: {
  value: number;
  className?: string;
  size?: "sm" | "md";
}) {
  const pct = Math.round(Math.min(100, Math.max(0, value <= 1 ? value * 100 : value)));
  const h = size === "md" ? "h-2" : "h-1.5";
  return (
    <div className={cn("w-full", className)}>
      <div className={cn("rounded-full bg-muted/60 overflow-hidden", h)}>
        <div
          className="h-full rounded-full bg-gradient-to-r from-cyan-600/90 via-teal-500 to-emerald-400/90 transition-[width] duration-700 ease-out motion-reduce:transition-none"
          style={{ width: `${pct}%` }}
        />
      </div>
    </div>
  );
}
