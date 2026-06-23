"use client";

import { useCallback, useEffect, useState } from "react";
import {
  X,
  Clock,
  Cpu,
  ShieldCheck,
  Gauge,
  Layers,
  Loader2,
  AlertTriangle,
} from "lucide-react";
import type { ForecastAuditRecord } from "@/lib/forecast-audit-types";
import { apiFetch } from "@/lib/utils";
import { formatTimestamp } from "@/lib/command-center-provenance";
import { cn } from "@/lib/utils";

function ValidatedBadge({ status }: { status: ForecastAuditRecord["validation_status"] }) {
  if (status.status === "not_applicable" || status.validated === null) {
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-border/50 bg-muted/20 px-2 py-0.5 text-[10px] text-muted-foreground">
        N/A (telemetry rules)
      </span>
    );
  }
  if (status.validated) {
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-[10px] font-semibold text-emerald-400">
        <ShieldCheck className="h-3 w-3" />
        Passed ({status.checks_passed} checks)
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 rounded-full border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-[10px] font-semibold text-amber-400">
      <AlertTriangle className="h-3 w-3" />
      Failed ({status.checks_failed} checks)
    </span>
  );
}

function AuditRow({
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

export default function ForecastAuditDrawer({
  forecastId,
  onClose,
}: {
  forecastId: string | null;
  onClose: () => void;
}) {
  const [record, setRecord] = useState<ForecastAuditRecord | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async (id: string) => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch<ForecastAuditRecord>(
        `/api/command-center/forecast-audit/${encodeURIComponent(id)}`,
      );
      setRecord(res.data ?? null);
      if (!res.data) setError("Forecast audit record not found");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load forecast audit");
      setRecord(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (forecastId) {
      load(forecastId);
    } else {
      setRecord(null);
      setError(null);
    }
  }, [forecastId, load]);

  if (!forecastId) return null;

  return (
    <>
      <button
        type="button"
        className="fixed inset-0 z-[62] bg-black/50 backdrop-blur-[2px]"
        onClick={onClose}
        aria-label="Close forecast audit"
      />
      <aside
        className="fixed right-0 top-0 z-[63] flex h-full w-full max-w-lg flex-col border-l border-border/50 bg-card/95 shadow-2xl backdrop-blur-md animate-fade-up"
        role="dialog"
        aria-labelledby="forecast-audit-title"
      >
        <div className="flex items-start justify-between gap-3 border-b border-border/40 px-4 py-4 bg-card/60">
          <div className="min-w-0">
            <p className="text-[9px] font-black uppercase tracking-[0.14em] text-cyan-400/90 mb-1">
              Forecast Audit Trail
            </p>
            <h2 id="forecast-audit-title" className="text-sm font-semibold text-foreground truncate">
              {record?.forecast_id ?? forecastId}
            </h2>
            <p className="text-[10px] text-muted-foreground mt-0.5">View Forecast Details</p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-border/40 p-1.5 text-muted-foreground hover:text-foreground hover:bg-muted/30 transition-colors shrink-0"
            aria-label="Close"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-4 space-y-2.5">
          {loading && (
            <div className="flex items-center justify-center gap-2 py-16 text-sm text-muted-foreground">
              <Loader2 className="h-4 w-4 animate-spin text-cyan-400" />
              Loading audit trail…
            </div>
          )}

          {error && !loading && (
            <div className="rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-3 text-sm text-red-300">
              {error}
            </div>
          )}

          {record && !loading && (
            <>
              <AuditRow label="Forecast ID" icon={<Layers className="h-3 w-3" />}>
                <span className="font-mono text-[11px] break-all">{record.forecast_id}</span>
              </AuditRow>

              <AuditRow label="Generated" icon={<Clock className="h-3 w-3" />}>
                <span className="font-mono text-[12px] text-muted-foreground">
                  {formatTimestamp(record.generated_at)}
                </span>
              </AuditRow>

              <AuditRow label="Source Model" icon={<Cpu className="h-3 w-3" />}>
                <span
                  className={cn(
                    "inline-flex rounded-md border px-2 py-0.5 text-[11px] font-semibold",
                    record.is_ml
                      ? "border-violet-500/30 bg-violet-500/10 text-violet-300"
                      : "border-amber-500/30 bg-amber-500/10 text-amber-300",
                  )}
                >
                  {record.source_model}
                </span>
                <p className="text-[10px] text-muted-foreground mt-1 font-mono">
                  v{record.model_version} · {record.prediction_source}
                </p>
              </AuditRow>

              <AuditRow label="Confidence" icon={<Gauge className="h-3 w-3" />}>
                <span className="font-mono text-teal-400 text-lg font-bold">{record.confidence}%</span>
                {record.probability_pct != null && (
                  <p className="text-[10px] text-muted-foreground mt-0.5">
                    Forecast probability: {record.probability_pct}%
                  </p>
                )}
              </AuditRow>

              <AuditRow label="Validation Status" icon={<ShieldCheck className="h-3 w-3" />}>
                <ValidatedBadge status={record.validation_status} />
                {record.validation_status.validated_at && (
                  <p className="text-[10px] text-muted-foreground mt-1 font-mono">
                    Validated {formatTimestamp(record.validation_status.validated_at)}
                  </p>
                )}
                {record.validation_status.warnings.length > 0 && (
                  <ul className="mt-2 space-y-1 text-[10px] text-amber-300/90">
                    {record.validation_status.warnings.map((w) => (
                      <li key={w}>? {w}</li>
                    ))}
                  </ul>
                )}
                {record.validation_status.errors.length > 0 && (
                  <ul className="mt-2 space-y-1 text-[10px] text-red-300/90">
                    {record.validation_status.errors.map((e) => (
                      <li key={e}>? {e}</li>
                    ))}
                  </ul>
                )}
              </AuditRow>

              <div className="rounded-lg border border-cyan-500/20 bg-cyan-500/5 px-3 py-2.5">
                <p className="text-[9px] font-bold uppercase tracking-wide text-cyan-400/90 mb-2">
                  Features Used ({record.features_used.length})
                </p>
                {record.features_used.length === 0 ? (
                  <p className="text-[11px] text-muted-foreground">No feature metadata available.</p>
                ) : (
                  <ul className="space-y-1.5 max-h-64 overflow-y-auto">
                    {record.features_used.map((f, i) => (
                      <li
                        key={`${f.name}-${i}`}
                        className="rounded-md border border-border/30 bg-card/20 px-2 py-1.5 text-[10px]"
                      >
                        <div className="flex items-start justify-between gap-2">
                          <span className="font-mono text-foreground/90">{f.name}</span>
                          {f.type && (
                            <span className="text-[8px] uppercase text-muted-foreground shrink-0">
                              {f.type.replace(/_/g, " ")}
                            </span>
                          )}
                        </div>
                        {f.value != null && f.value !== "" && (
                          <p className="text-muted-foreground mt-0.5 tabular-nums">
                            {typeof f.value === "number" ? f.value.toFixed(4).replace(/\.?0+$/, "") : String(f.value)}
                          </p>
                        )}
                        {f.importance != null && (
                          <p className="text-teal-400/80 mt-0.5">
                            importance: {f.importance}
                            {f.direction ? ` (${f.direction})` : ""}
                          </p>
                        )}
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              {record.message && (
                <div className="rounded-lg border border-border/30 bg-muted/10 px-3 py-2.5">
                  <p className="text-[9px] font-bold uppercase tracking-wide text-muted-foreground mb-1">
                    Forecast narrative
                  </p>
                  <p className="text-[11px] text-foreground/85 leading-relaxed">{record.message}</p>
                </div>
              )}
            </>
          )}
        </div>
      </aside>
    </>
  );
}
