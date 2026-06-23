"use client";

/**
 * StalenessAlertsWidget
 * =====================
 * Displays active model_health staleness alerts raised by ValidationService.
 *
 * Data source:  GET /api/alerts/?agent_type=model_health&resolved=false&per_page=20
 * Resolve:      POST /api/alerts/{id}/resolve
 * Refresh:      on refreshKey prop change + auto every 30 s
 *
 * States:
 *   Loading  — skeleton rows
 *   Empty    — green "All Predictions Fresh" confirmation
 *   Alerts   — list of open staleness warnings with domain, age, resolve button
 */

import { useCallback, useEffect, useRef, useState } from "react";
import {
  Clock, CheckCircle2, AlertTriangle, RefreshCw, Loader2, X,
} from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useApi } from "@/hooks/useApi";
import { useOperatorContext } from "@/contexts/OperatorContext";

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

interface StalenessAlertMeta {
  domain:             string | null;
  age_seconds:        number;
  limit_seconds:      number;
  check_level:        "warn" | "fail";
  confidence_penalty: number;
  prediction_source:  string;
  prediction_status:  string;
}

interface StalenessAlert {
  id:          number;
  agent_type:  string;
  severity:    string;
  title:       string;
  description: string;
  metadata:    StalenessAlertMeta;
  is_resolved: boolean;
  created_at:  string;
}

interface AlertListResponse {
  items:       StalenessAlert[];
  total:       number;
  page:        number;
  total_pages: number;
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function fmtAge(seconds: number): string {
  if (seconds < 60)   return `${Math.round(seconds)}s`;
  if (seconds < 3600) return `${(seconds / 60).toFixed(1)}m`;
  return `${(seconds / 3600).toFixed(1)}h`;
}

function fmtDomain(domain: string | null): string {
  if (!domain) return "Unknown";
  return domain
    .split("_")
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
    .join(" ");
}

function staleness(meta: StalenessAlertMeta): number {
  if (!meta.limit_seconds) return 0;
  return Math.min(100, Math.round((meta.age_seconds / meta.limit_seconds) * 100));
}

// ---------------------------------------------------------------------------
// Sub-components
// ---------------------------------------------------------------------------

function AlertRow({
  alert,
  onResolve,
  resolving,
}: {
  alert:     StalenessAlert;
  onResolve: (id: number) => void;
  resolving: boolean;
}) {
  const meta  = alert.metadata || {};
  const pct   = staleness(meta);
  const isCrit = meta.check_level === "fail";

  const barColor = isCrit
    ? "bg-red-500"
    : pct > 80
    ? "bg-orange-400"
    : "bg-yellow-400";

  return (
    <div className="flex items-start gap-3 p-3 rounded-lg bg-gray-800/50 border border-gray-700/60 hover:border-yellow-500/40 transition-colors">
      {/* Icon */}
      <div className={`mt-0.5 flex-shrink-0 ${isCrit ? "text-red-400" : "text-yellow-400"}`}>
        <AlertTriangle className="h-4 w-4" />
      </div>

      {/* Body */}
      <div className="flex-1 min-w-0">
        {/* Header row */}
        <div className="flex items-center gap-2 flex-wrap mb-1">
          <span className="text-sm font-semibold text-white">
            {fmtDomain(meta.domain)}
          </span>
          <Badge
            className={
              isCrit
                ? "bg-red-500/20 text-red-300 border-red-500/40 text-[10px]"
                : "bg-yellow-500/20 text-yellow-300 border-yellow-500/40 text-[10px]"
            }
          >
            {isCrit ? "STALE" : "APPROACHING"}
          </Badge>
          {meta.prediction_source && (
            <span className="text-[10px] text-gray-500">
              {meta.prediction_source}
            </span>
          )}
        </div>

        {/* Age / limit bar */}
        <div className="mb-1">
          <div className="flex justify-between text-[10px] text-gray-400 mb-0.5">
            <span>Age: {fmtAge(meta.age_seconds)}</span>
            <span>Limit: {fmtAge(meta.limit_seconds)}</span>
          </div>
          <div className="h-1.5 rounded-full bg-gray-700 overflow-hidden">
            <div
              className={`h-full rounded-full transition-all ${barColor}`}
              style={{ width: `${pct}%` }}
            />
          </div>
        </div>

        {/* Description (truncated) */}
        <p className="text-[11px] text-gray-400 line-clamp-2 leading-relaxed">
          {alert.description}
        </p>

        {/* Penalty badge */}
        {meta.confidence_penalty > 0 && (
          <span className="inline-block mt-1 text-[10px] text-orange-300/80 bg-orange-900/30 rounded px-1.5 py-0.5">
            -{meta.confidence_penalty} confidence pts
          </span>
        )}
      </div>

      {/* Resolve button */}
      <Button
        size="sm"
        variant="ghost"
        className="flex-shrink-0 h-7 w-7 p-0 text-gray-500 hover:text-white hover:bg-gray-700"
        title="Resolve alert"
        onClick={() => onResolve(alert.id)}
        disabled={resolving}
      >
        {resolving ? (
          <Loader2 className="h-3.5 w-3.5 animate-spin" />
        ) : (
          <X className="h-3.5 w-3.5" />
        )}
      </Button>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Main widget
// ---------------------------------------------------------------------------

interface Props {
  refreshKey?: number;
}

export default function StalenessAlertsWidget({ refreshKey }: Props) {
  const { operatorId } = useOperatorContext();
  const listApi        = useApi<AlertListResponse>();
  const intervalRef    = useRef<ReturnType<typeof setInterval> | null>(null);
  const [resolving, setResolving] = useState<Record<number, boolean>>({});

  const load = useCallback(() => {
    const params = new URLSearchParams({
      agent_type: "model_health",
      resolved:   "false",
      per_page:   "20",
    });
    if (operatorId) params.set("operator_id", operatorId);
    listApi.execute(`/api/alerts/?${params.toString()}`);
  }, [operatorId]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    load();
    intervalRef.current = setInterval(load, 30_000);
    return () => {
      if (intervalRef.current) clearInterval(intervalRef.current);
    };
  }, [load, refreshKey]);

  const handleResolve = useCallback(
    async (id: number) => {
      setResolving((prev) => ({ ...prev, [id]: true }));
      try {
        await fetch(`/api/alerts/${id}/resolve`, { method: "POST" });
        load();
      } finally {
        setResolving((prev) => {
          const next = { ...prev };
          delete next[id];
          return next;
        });
      }
    },
    [load],
  );

  const alerts: StalenessAlert[] = listApi.data?.items ?? [];
  const isLoading = listApi.loading && !listApi.data;

  return (
    <Card className="bg-gray-900 border-gray-700/60 shadow-lg">
      <CardHeader className="pb-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <div className="p-1.5 rounded-lg bg-yellow-500/10">
              <Clock className="h-4 w-4 text-yellow-400" />
            </div>
            <div>
              <CardTitle className="text-sm font-semibold text-white">
                Prediction Freshness Alerts
              </CardTitle>
              <p className="text-[11px] text-gray-500 mt-0.5">
                model_health · auto-resolved when predictions become fresh
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            {/* Alert count badge */}
            {!isLoading && alerts.length > 0 && (
              <Badge className="bg-yellow-500/20 text-yellow-300 border-yellow-500/40 text-xs">
                {alerts.length} open
              </Badge>
            )}
            <Button
              size="sm"
              variant="ghost"
              className="h-7 w-7 p-0 text-gray-500 hover:text-white hover:bg-gray-700"
              onClick={load}
              disabled={listApi.loading}
              title="Refresh"
            >
              <RefreshCw
                className={`h-3.5 w-3.5 ${listApi.loading ? "animate-spin" : ""}`}
              />
            </Button>
          </div>
        </div>
      </CardHeader>

      <CardContent className="pt-0">
        {/* Loading skeletons */}
        {isLoading && (
          <div className="space-y-2">
            {[1, 2].map((i) => (
              <Skeleton key={i} className="h-16 w-full rounded-lg bg-gray-800" />
            ))}
          </div>
        )}

        {/* All fresh — empty state */}
        {!isLoading && alerts.length === 0 && (
          <div className="flex flex-col items-center justify-center py-6 gap-2">
            <div className="p-2.5 rounded-full bg-emerald-500/10">
              <CheckCircle2 className="h-5 w-5 text-emerald-400" />
            </div>
            <p className="text-sm font-medium text-emerald-400">
              All Predictions Fresh
            </p>
            <p className="text-[11px] text-gray-500 text-center max-w-xs">
              No staleness violations detected. All domain predictions are
              within their configured freshness limits.
            </p>
          </div>
        )}

        {/* Alert list */}
        {!isLoading && alerts.length > 0 && (
          <div className="space-y-2">
            {alerts.map((alert) => (
              <AlertRow
                key={alert.id}
                alert={alert}
                onResolve={handleResolve}
                resolving={!!resolving[alert.id]}
              />
            ))}

            {/* Footer summary */}
            <div className="pt-1 text-[10px] text-gray-600 text-center">
              Alerts auto-resolve when prediction freshness is restored.
              Severity: warning · Agent: model_health
            </div>
          </div>
        )}

        {/* API error */}
        {listApi.error && (
          <p className="text-xs text-red-400 text-center py-4">
            Failed to load staleness alerts. {listApi.error}
          </p>
        )}
      </CardContent>
    </Card>
  );
}
