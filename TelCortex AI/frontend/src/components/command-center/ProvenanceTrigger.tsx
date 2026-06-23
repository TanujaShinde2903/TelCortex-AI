"use client";

import { Info } from "lucide-react";
import { useProvenance } from "@/contexts/ProvenanceContext";
import { cn } from "@/lib/utils";

export default function ProvenanceTrigger({
  id,
  className,
  size = "sm",
}: {
  id: string;
  className?: string;
  size?: "sm" | "xs";
}) {
  const { openProvenance, hasProvenance } = useProvenance();
  if (!hasProvenance(id)) return null;

  const iconClass = size === "xs" ? "h-2.5 w-2.5" : "h-3 w-3";
  const padClass = size === "xs" ? "p-0" : "p-0.5";

  return (
    <button
      type="button"
      onClick={(e) => {
        e.stopPropagation();
        e.preventDefault();
        openProvenance(id);
      }}
      className={cn(
        "shrink-0 rounded-full text-muted-foreground hover:text-teal-400 hover:bg-teal-500/10 transition-colors",
        padClass,
        className,
      )}
      title="Data provenance"
      aria-label={`View provenance for ${id}`}
    >
      <Info className={iconClass} />
    </button>
  );
}
