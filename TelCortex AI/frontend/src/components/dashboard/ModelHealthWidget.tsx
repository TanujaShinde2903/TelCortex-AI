 "use client";

/**
 * ModelHealthWidget
 * =================
 * Unified ML model health dashboard widget.
 *
 * Data source:  GET /api/model-health/
 * Refresh:      on refreshKey prop change + auto every 60 s
 *
 * Displays all five prediction domains in a compact table:
 *   Domain  |  Algorithm  |  Version  |  Accuracy  |  F1  |  ROC-AUC  |  Last Trained  |  Status
 *
 * Metric bars are colour-coded:
 *   green  — AUC ? 0.80  (Healthy)
 *   yellow — AUC ? 0.65  (Degraded)
 *   red    — AUC < 0.65   (At Risk)
 *   grey   — rule engine  (no ML metrics)
 */

import { useCallback, useEffect, useRef } from "react";
import {
  Activity, RefreshCw, Loader2, UserMinus,
  Shield, Radio, DollarSign, TowerControl, CheckCircle2, AlertTriangle, XCircle,
} from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useApi } from "@/hooks/useApi";
import { useOperatorContext } from "@/contexts/OperatorContext";
import type {
  AllHealthResponse,
  ModelHealthRecord,
  HealthGrade,
  HealthDomain,
} from "@/lib/model-health-types";
import {
  GRADE_BG, GRADE_DOT, GRADE_LABEL, GRADE_COLOR,
  ALGO_BADGE, DOMAIN_LABEL,
  metricBarColor, fmtMetric, relativeTrainedAt,
} from "@/lib/model-health-types";

// ---------------------------------------------------------------------------
// Domain metadata
// ---------------------------------------------------------------------------

const DOMAIN_ICON: Record<HealthDomain | string, React.ElementType> = {
  churn:           UserMinus,
  fraud:           Shield,
  congestion:      Radio,
  revenue_leakage: DollarSign,
  tower_failure:   TowerControl,
};

const DOMAIN_COLOR: Record<HealthDomain | string, string> = {
  churn:           "text-rose-400",
  fraud:           "text-red-400",
  congestion:      "text-amber-400",
  revenue_leakage: "text-emerald-400",
  tower_failure:   "text-orange-400",
};

const DOMAIN_ORDER: HealthDomain[] = [
  "churn", "fraud", "congestion", "revenue_leakage", "tower_failure",
];

// ---------------------------------------------------------------------------
// Small metric bar
// ---------------------------------------------------------------------------

function MetricBar({ value }: { value: number | null }) {
  const w    = value !== null ? Math.min(100, Math.round(value * 100)) : 0;
  const fill = metricBarColor(value);
  return (
    <div className="flex items-center gap-1.5">
      <div className="w-14 h-1 rounded-full bg-white/10 overflow-hidden">
        <div className={`h-full rounded-full ${fill}`} style={{ width: `${w}%` }} />
      </div>
      <span className="text-[10px] tabular-nums w-10 text-right font-medium">
        {fmtMetric(value)}
      </span>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Status dot + badge
// ---------------------------------------------------------------------------

function GradeBadge({ grade }: { grade: HealthGrade }) {
  const cls = GRADE_BG[grade] ?? GRADE_BG.no_ml;
  return (
    <span className={`inline-flex items-center gap-1 text-[9px] px-1.5 py-0.5 rounded border font-semibold ${cls}`}>
      <span className={`h-1.5 w-1.5 rounded-full ${GRADE_DOT[grade] ?? "bg-zinc-500"}`} />
      {GRADE_LABEL[grade]}
    </span>
  );
}

// ---------------------------------------------------------------------------
// Algorithm badge
// ---------------------------------------------------------------------------

function AlgoBadge({ algo }: { algo: string }) {
  const cls = ALGO_BADGE[algo] ?? "bg-zinc-500/15 text-zinc-400 border-zinc-500/30";
  return (
    <span className={`text-[9px] px-1.5 py-0.5 rounded border font-semibold uppercase tracking-wide ${cls}`}>
      {algo.replace(/_/g, " ")}
    </span>
  );
}

// ---------------------------------------------------------------------------
// Single domain row
// ---------------------------------------------------------------------------

function DomainRow({ record }: { record: ModelHealthRecord }) {
  const domain = record.domain as HealthDomain;
  const Icon   = DOMAIN_ICON[domain] ?? Activity;
  const color  = DOMAIN_COLOR[domain] ?? "text-muted-foreground";

  return (
    <div className="grid grid-cols-[1.6fr_1.2fr_1.2fr_1.2fr_1.2fr_1.2fr_1.4fr_1.1fr] gap-2 items-center px-4 py-2.5 hover:bg-white/[0.03] transition-colors text-xs border-b border-white/5 last:border-0">
      {/* Domain */}
      <div className="flex items-center gap-2 min-w-0">
        <Icon className={`h-3.5 w-3.5 ${color} flex-shrink-0`} />
        <span className="font-medium text-foreground/90 truncate">
          {DOMAIN_LABEL[domain] ?? domain}
        </span>
      </div>

      {/* Algorithm */}
      <div><AlgoBadge algo={record.algorithm} /></div>

      {/* Version */}
      <span className="font-mono text-[10px] text-muted-foreground truncate">
        {record.model_version}
      </span>

      {/* Accuracy */}
      <MetricBar value={record.accuracy} />

      {/* F1 */}
      <MetricBar value={record.f1} />

      {/* ROC-AUC */}
      <MetricBar value={record.roc_auc} />

      {/* Last trained */}
      <span className="text-[10px] text-muted-foreground tabular-nums">
        {relativeTrainedAt(record.last_trained_at)}
      </span>

      {/* Status */}
      <GradeBadge grade={record.health_grade as HealthGrade} />
    </div>
  );
}

// ---------------------------------------------------------------------------
// Summary KPI chips
// ---------------------------------------------------------------------------

function SummaryChip({
  icon: Icon,
  label,
  value,
  cls,
}: {
  icon: React.ElementType;
  label: string;
  value: number;
  cls: string;
}) {
  return (
    <div className={`flex items-center gap-1.5 text-[10px] px-2.5 py-1 rounded-full border ${cls}`}>
      <Icon className="h-3 w-3 flex-shrink-0" />
      <span className="font-semibold tabular-nums">{value}</span>
      <span className="text-muted-foreground">{label}</span>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Main widget
// ---------------------------------------------------------------------------

interface ModelHealthWidgetProps {
  refreshKey?: number;
}

export default function ModelHealthWidget({ refreshKey = 0 }: ModelHealthWidgetProps) {
  const { operatorId } = useOperatorContext();
  const { data, loading, error, execute } = useApi<AllHealthResponse>();
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const load = useCallback(() => {
    execute(`/api/model-health/?operator_id=${operatorId}`);
  }, [operatorId, execute]);

  // Load on mount + refreshKey changes
  useEffect(() => { load(); }, [load, refreshKey]);

  // Auto-refresh every 60 s
  useEffect(() => {
    timerRef.current = setInterval(load, 60_000);
    return () => { if (timerRef.current) clearInterval(timerRef.current); };
  }, [load]);

  const summary = data?.summary;
  const records = data?.data;

  return (
    <Card className="glass border-white/10">
      <CardHeader className="pb-3">
        <div className="flex items-center justify-between flex-wrap gap-2">
          <CardTitle className="text-sm font-semibold flex items-center gap-2">
            <Activity className="h-4 w-4 text-violet-400" />
            Model Health
            <span className="text-xs font-normal text-muted-foreground">
              — all 5 prediction domains
            </span>
          </CardTitle>

          <div className="flex items-center gap-2 flex-wrap">
            {/* Summary KPI chips */}
            {summary && !loading && (
              <>
                <SummaryChip
                  icon={CheckCircle2}
                  label="healthy"
                  value={summary.healthy}
                  cls="bg-emerald-500/10 text-emerald-400 border-emerald-500/25"
                />
                {summary.degraded > 0 && (
                  <SummaryChip
                    icon={AlertTriangle}
                    label="degraded"
                    value={summary.degraded}
                    cls="bg-yellow-500/10 text-yellow-400 border-yellow-500/25"
                  />
                )}
                {summary.at_risk > 0 && (
                  <SummaryChip
                    icon={XCircle}
                    label="at risk"
                    value={summary.at_risk}
                    cls="bg-red-500/10 text-red-400 border-red-500/25"
                  />
                )}
                <SummaryChip
                  icon={Activity}
                  label="active ML"
                  value={summary.ml_models_active}
                  cls="bg-blue-500/10 text-blue-300 border-blue-500/25"
                />
              </>
            )}

            {/* Refresh button */}
            <button
              onClick={load}
              disabled={loading}
              className="p-1.5 rounded-lg text-muted-foreground hover:text-foreground hover:bg-white/5 transition-colors disabled:opacity-50"
              title="Refresh model health"
            >
              {loading
                ? <Loader2 className="h-3.5 w-3.5 animate-spin" />
                : <RefreshCw className="h-3.5 w-3.5" />}
            </button>
          </div>
        </div>
      </CardHeader>

      <CardContent className="p-0">
        {error && (
          <div className="flex items-center gap-2 text-xs text-amber-400 bg-amber-500/10 border-b border-amber-500/20 px-4 py-2">
            <AlertTriangle className="h-3.5 w-3.5 flex-shrink-0" />
            {error}
          </div>
        )}

        {/* Table header */}
        <div className="grid grid-cols-[1.6fr_1.2fr_1.2fr_1.2fr_1.2fr_1.2fr_1.4fr_1.1fr] gap-2 px-4 py-2 border-b border-white/8 bg-white/[0.02]">
          {["Domain", "Algorithm", "Version", "Accuracy", "F1", "ROC-AUC", "Last Trained", "Status"].map((h) => (
            <span key={h} className="text-[9px] uppercase tracking-wider font-bold text-muted-foreground">
              {h}
            </span>
          ))}
        </div>

        {/* Rows */}
        {loading ? (
          <div className="space-y-0">
            {DOMAIN_ORDER.map((d) => (
              <div key={d} className="px-4 py-3 border-b border-white/5 last:border-0">
                <Skeleton className="h-4 w-full" />
              </div>
            ))}
          </div>
        ) : records ? (
          <div>
            {DOMAIN_ORDER.map((domain) => {
              const rec = records[domain];
              if (!rec) return null;
              return <DomainRow key={domain} record={rec} />;
            })}
          </div>
        ) : (
          <p className="text-xs text-muted-foreground text-center py-8">
            No model health data. Train a model or call{" "}
            <code className="font-mono text-violet-400">POST /api/model-health/sync</code>.
          </p>
        )}

        {/* Footer */}
        {!loading && records && (
          <div className="px-4 py-2.5 border-t border-white/5 bg-white/[0.01] flex items-center justify-between gap-2">
            <p className="text-[9px] text-muted-foreground/60">
              Stored in{" "}
              <span className="font-semibold text-violet-400">model_health</span> table
              · synced from{" "}
              <span className="font-semibold text-teal-400">ModelMetrics</span> on startup
            </p>
            {data?.generated_at && (
              <span className="text-[9px] text-muted-foreground/50 tabular-nums">
                {new Date(data.generated_at).toLocaleTimeString([], {
                  hour: "2-digit", minute: "2-digit", second: "2-digit",
                })}
              </span>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
