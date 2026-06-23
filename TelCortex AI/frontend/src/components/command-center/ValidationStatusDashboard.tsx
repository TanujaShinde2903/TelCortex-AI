"use client";

import { useEffect, useMemo, useState, type ReactNode } from "react";
import {
  CheckCircle2,
  AlertTriangle,
  Clock,
  Database,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import type {
  SectionValidationStatus,
  ValidationSectionId,
  ValidationStatusDashboard,
} from "@/lib/validation-status-types";

const SECTION_ACCENT: Record<
  ValidationSectionId,
  { border: string; bg: string; text: string; dot: string }
> = {
  detection: {
    border: "border-red-500/30",
    bg: "bg-red-500/6",
    text: "text-red-400",
    dot: "bg-red-400",
  },
  forecast: {
    border: "border-cyan-500/30",
    bg: "bg-cyan-500/6",
    text: "text-cyan-400",
    dot: "bg-cyan-400",
  },
  coordination: {
    border: "border-violet-500/30",
    bg: "bg-violet-500/6",
    text: "text-violet-400",
    dot: "bg-violet-400",
  },
  impact: {
    border: "border-amber-500/30",
    bg: "bg-amber-500/6",
    text: "text-amber-400",
    dot: "bg-amber-400",
  },
};

function formatTime(iso: string): string {
  if (!iso) return "-";
  try {
    return new Date(iso).toLocaleTimeString([], {
      hour: "numeric",
      minute: "2-digit",
      hour12: true,
    });
  } catch {
    return "-";
  }
}

function formatFreshness(seconds: number): string {
  if (seconds < 60) return `${seconds} second${seconds === 1 ? "" : "s"}`;
  const mins = Math.floor(seconds / 60);
  if (mins < 60) return `${mins} minute${mins === 1 ? "" : "s"}`;
  const hrs = Math.floor(mins / 60);
  return `${hrs} hour${hrs === 1 ? "" : "s"}`;
}

function liveFreshnessSeconds(lastRefresh: string, tick: number): number {
  void tick;
  if (!lastRefresh) return 0;
  try {
    const ts = new Date(lastRefresh).getTime();
    if (Number.isNaN(ts)) return 0;
    return Math.max(0, Math.floor((Date.now() - ts) / 1000));
  } catch {
    return 0;
  }
}

function StatusRow({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex items-start justify-between gap-3 text-[10px]">
      <span className="text-muted-foreground shrink-0">{label}</span>
      <span className="text-right font-medium text-foreground/90 leading-snug">{children}</span>
    </div>
  );
}

function SectionCard({ status }: { status: SectionValidationStatus }) {
  const accent = SECTION_ACCENT[status.section] ?? SECTION_ACCENT.detection;
  const [tick, setTick] = useState(0);

  useEffect(() => {
    const id = setInterval(() => setTick((t) => t + 1), 1000);
    return () => clearInterval(id);
  }, []);

  const freshness = liveFreshnessSeconds(status.last_refresh, tick);
  const warnings = status.warnings?.filter(Boolean) ?? [];

  return (
    <div
      className={`rounded-xl border ${accent.border} ${accent.bg} p-3.5 flex flex-col gap-2.5 min-w-0`}
    >
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 min-w-0">
          <span className={`h-2 w-2 rounded-full shrink-0 ${accent.dot}`} />
          <span className={`text-[11px] font-bold uppercase tracking-wide ${accent.text}`}>
            {status.label}
          </span>
        </div>
        {status.validated ? (
          <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400 shrink-0" aria-label="Validated" />
        ) : (
          <XCircle className="h-3.5 w-3.5 text-amber-400 shrink-0" aria-label="Not validated" />
        )}
      </div>

      <div className="space-y-1.5">
        <StatusRow label="Validated">
          <span className={status.validated ? "text-emerald-400" : "text-amber-400"}>
            {status.validated ? "Yes" : "No"}
          </span>
        </StatusRow>
        <StatusRow label="Confidence">
          <span className="tabular-nums">{status.confidence}%</span>
        </StatusRow>
        <StatusRow label="Warnings">
          {warnings.length === 0 ? (
            <span className="text-muted-foreground">None</span>
          ) : (
            <span className="text-amber-400/90 max-w-[160px]">{warnings[0]}</span>
          )}
        </StatusRow>
        {warnings.length > 1 && (
          <p className="text-[9px] text-amber-400/70 text-right leading-snug">
            +{warnings.length - 1} more warning{warnings.length > 2 ? "s" : ""}
          </p>
        )}
        <StatusRow label="Last Refresh">
          <span className="tabular-nums flex items-center gap-1 justify-end">
            <Clock className="h-3 w-3 text-muted-foreground" />
            {formatTime(status.last_refresh)}
          </span>
        </StatusRow>
        <StatusRow label="Data Freshness">
          <span className="tabular-nums">{formatFreshness(freshness)}</span>
        </StatusRow>
        <StatusRow label="Source">
          <span className="flex items-center gap-1 justify-end text-teal-400/90">
            <Database className="h-3 w-3" />
            {status.source}
          </span>
        </StatusRow>
      </div>
    </div>
  );
}

const SECTION_ORDER: ValidationSectionId[] = [
  "detection",
  "forecast",
  "coordination",
  "impact",
];

interface ValidationStatusDashboardProps {
  dashboard: ValidationStatusDashboard | null | undefined;
  compact?: boolean;
}

export default function ValidationStatusDashboard({
  dashboard,
  compact = false,
}: ValidationStatusDashboardProps) {
  const sections = useMemo(() => {
    const list = dashboard?.sections ?? [];
    const byId = new Map(list.map((s) => [s.section, s]));
    return SECTION_ORDER.map((id) => byId.get(id)).filter(Boolean) as SectionValidationStatus[];
  }, [dashboard]);

  if (!sections.length) {
    return (
      <div className="rounded-xl border border-border/30 bg-card/15 px-4 py-6 text-center text-[11px] text-muted-foreground">
        Validation status unavailable - awaiting PredictionService data.
      </div>
    );
  }

  return (
    <div className={compact ? "space-y-2" : "space-y-3"}>
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-4 w-4 text-teal-400" />
          <h3 className="text-[11px] font-bold uppercase tracking-wider text-foreground/90">
            Validation Status
          </h3>
        </div>
        <span className="text-[9px] text-muted-foreground font-mono">
          via {dashboard?.source ?? "ValidationService"}
        </span>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3">
        {sections.map((s) => (
          <SectionCard key={s.section} status={s} />
        ))}
      </div>

      {sections.some((s) => (s.warnings?.length ?? 0) > 0) && (
        <p className="text-[9px] text-muted-foreground/80 flex items-start gap-1.5">
          <AlertTriangle className="h-3 w-3 text-amber-400 shrink-0 mt-0.5" />
          Warnings reflect ValidationService checks (freshness, source, model availability) - not billing records.
        </p>
      )}
    </div>
  );
}
