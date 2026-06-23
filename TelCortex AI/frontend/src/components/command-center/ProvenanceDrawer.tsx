"use client";

import { X, Database, Cpu, ShieldCheck, Clock, Gauge } from "lucide-react";
import type { MetricProvenance } from "@/lib/command-center-provenance";
import { formatTimestamp } from "@/lib/command-center-provenance";

const SECTION_LABELS: Record<MetricProvenance["section"], string> = {
  detection: "Detection",
  forecast: "Forecast",
  coordination: "Coordination",
  impact: "Impact & Recovery",
};

function ValidatedBadge({ validated }: { validated: boolean | null }) {
  if (validated === null) {
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-border/50 bg-muted/20 px-2 py-0.5 text-[10px] text-muted-foreground">
        N/A
      </span>
    );
  }
  return validated ? (
    <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-[10px] font-semibold text-emerald-400">
      <ShieldCheck className="h-3 w-3" />
      Yes
    </span>
  ) : (
    <span className="inline-flex items-center gap-1 rounded-full border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-[10px] font-semibold text-amber-400">
      No
    </span>
  );
}

function ProvenanceRow({
  label,
  children,
  icon,
}: {
  label: string;
  children: React.ReactNode;
  icon?: React.ReactNode;
}) {
  return (
    <div className="rounded-lg border border-border/35 bg-card/25 px-3 py-2.5">
      <div className="flex items-center gap-1.5 text-[9px] font-bold uppercase tracking-wide text-muted-foreground mb-1">
        {icon}
        {label}
      </div>
      <div className="text-[13px] font-medium text-foreground/95">{children}</div>
    </div>
  );
}

export default function ProvenanceDrawer({
  metric,
  onClose,
}: {
  metric: MetricProvenance | null;
  onClose: () => void;
}) {
  if (!metric) return null;

  return (
    <>
      <button
        type="button"
        className="fixed inset-0 z-[60] bg-black/50 backdrop-blur-[2px]"
        onClick={onClose}
        aria-label="Close provenance panel"
      />
      <aside
        className="fixed right-0 top-0 z-[61] flex h-full w-full max-w-md flex-col border-l border-border/50 bg-card/95 shadow-2xl backdrop-blur-md animate-fade-up"
        role="dialog"
        aria-labelledby="provenance-title"
      >
        <div className="flex items-start justify-between gap-3 border-b border-border/40 px-4 py-4 bg-card/60">
          <div>
            <p className="text-[9px] font-black uppercase tracking-[0.14em] text-teal-400/90 mb-1">
              Data Provenance
            </p>
            <h2 id="provenance-title" className="text-sm font-semibold text-foreground">
              {metric.label}
            </h2>
            <p className="text-[10px] text-muted-foreground mt-0.5">
              {SECTION_LABELS[metric.section]}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-border/40 p-1.5 text-muted-foreground hover:text-foreground hover:bg-muted/30 transition-colors"
            aria-label="Close"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-4 space-y-2.5">
          <ProvenanceRow label="Value">
            <span className="text-xl font-bold tabular-nums text-teal-400">{metric.value}</span>
          </ProvenanceRow>

          <ProvenanceRow label="Source" icon={<Database className="h-3 w-3" />}>
            {metric.source}
          </ProvenanceRow>

          <ProvenanceRow label="Model" icon={<Cpu className="h-3 w-3" />}>
            {metric.model_name}
          </ProvenanceRow>

          <ProvenanceRow label="Version">
            <span className="font-mono text-[12px]">{metric.model_version}</span>
          </ProvenanceRow>

          <ProvenanceRow label="Validated" icon={<ShieldCheck className="h-3 w-3" />}>
            <ValidatedBadge validated={metric.validated} />
          </ProvenanceRow>

          <ProvenanceRow label="Confidence" icon={<Gauge className="h-3 w-3" />}>
            {metric.confidence != null ? (
              <span className="font-mono text-teal-400">{metric.confidence}%</span>
            ) : (
              <span className="text-muted-foreground">—</span>
            )}
          </ProvenanceRow>

          <ProvenanceRow label="Generated" icon={<Clock className="h-3 w-3" />}>
            <span className="font-mono text-[12px] text-muted-foreground">
              {formatTimestamp(metric.generated_at)}
            </span>
          </ProvenanceRow>

          {metric.notes && (
            <div className="rounded-lg border border-violet-500/20 bg-violet-500/5 px-3 py-2.5 mt-2">
              <p className="text-[9px] font-bold uppercase tracking-wide text-violet-400/90 mb-1">
                Context
              </p>
              <p className="text-[11px] text-foreground/85 leading-relaxed">{metric.notes}</p>
            </div>
          )}
        </div>
      </aside>
    </>
  );
}
