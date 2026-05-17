"use client";

import { useEffect, useState } from "react";
import { Database, Trash2, Loader2, Clock, HardDrive } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { useApi } from "@/hooks/useApi";
import { API_URL } from "@/lib/utils";

interface TableStats {
  total: number;
  oldest?: string | null;
  expiring?: number;
  resolved?: number;
}

interface RetentionStats {
  retention_policy: {
    cdr_days: number;
    alert_days: number;
    metric_days: number;
  };
  tables: {
    cdr_records: TableStats;
    agent_results: { total: number };
    alerts: TableStats;
    network_metrics: TableStats;
  };
  estimated_cleanup: number;
}

interface CleanupResult {
  cdr_records_deleted: number;
  agent_results_deleted: number;
  alerts_deleted: number;
  metrics_deleted: number;
  total_deleted: number;
}

export default function RetentionCard({ refreshKey }: { refreshKey?: number }) {
  const statsApi = useApi<RetentionStats>();
  const [cleaning, setCleaning] = useState(false);
  const [lastResult, setLastResult] = useState<CleanupResult | null>(null);

  useEffect(() => {
    statsApi.execute("/api/admin/retention-stats");
  }, [refreshKey]); // eslint-disable-line react-hooks/exhaustive-deps

  const handleCleanup = async () => {
    setCleaning(true);
    setLastResult(null);
    try {
      const res = await fetch(`${API_URL}/api/admin/cleanup`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...(typeof window !== "undefined" && localStorage.getItem("TelCortex_token")
            ? { Authorization: `Bearer ${localStorage.getItem("TelCortex_token")}` }
            : {}),
        },
      });
      const json = await res.json();
      if (res.ok && json.data) {
        setLastResult(json.data);
        statsApi.execute("/api/admin/retention-stats");
      }
    } catch { /* ignore */ } finally {
      setCleaning(false);
    }
  };

  const stats = statsApi.data;
  const totalRecords = stats
    ? stats.tables.cdr_records.total + stats.tables.agent_results.total +
      stats.tables.alerts.total + stats.tables.network_metrics.total
    : 0;

  return (
    <Card className="glass">
      <CardHeader className="pb-3">
        <div className="flex items-center justify-between">
          <CardTitle className="text-sm font-medium flex items-center gap-2">
            <div className="p-1 rounded-md bg-orange-500/15">
              <Database className="h-3.5 w-3.5 text-orange-400" />
            </div>
            Data Retention
          </CardTitle>
          <Button
            size="sm"
            variant="outline"
            className="h-6 text-[10px] px-2 gap-1"
            onClick={handleCleanup}
            disabled={cleaning || !stats || stats.estimated_cleanup === 0}
          >
            {cleaning ? <Loader2 className="h-3 w-3 animate-spin" /> : <Trash2 className="h-3 w-3" />}
            Cleanup
          </Button>
        </div>
      </CardHeader>
      <CardContent className="space-y-3">
        {statsApi.loading && !stats ? (
          <div className="flex items-center justify-center py-4 gap-2 text-xs text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin" /> Loading...
          </div>
        ) : stats ? (
          <>
            <div className="flex items-center justify-between text-xs">
              <span className="text-muted-foreground flex items-center gap-1">
                <HardDrive className="h-3 w-3" /> Total Records
              </span>
              <span className="font-medium">{totalRecords.toLocaleString()}</span>
            </div>

            <div className="space-y-1.5">
              {([
                ["CDR Records", stats.tables.cdr_records, stats.retention_policy.cdr_days],
                ["Alerts", stats.tables.alerts, stats.retention_policy.alert_days],
                ["Network Metrics", stats.tables.network_metrics, stats.retention_policy.metric_days],
              ] as [string, TableStats, number][]).map(([label, table, days]) => (
                <div key={label} className="flex items-center justify-between text-[11px]">
                  <span className="text-muted-foreground">{label}</span>
                  <div className="flex items-center gap-1.5">
                    <span className="font-mono">{table.total.toLocaleString()}</span>
                    {(table.expiring ?? 0) > 0 && (
                      <Badge variant="outline" className="text-[8px] border-amber-500/30 text-amber-400 px-1">
                        {table.expiring} expiring
                      </Badge>
                    )}
                    <span className="text-[9px] text-muted-foreground">({days}d)</span>
                  </div>
                </div>
              ))}
              <div className="flex items-center justify-between text-[11px]">
                <span className="text-muted-foreground">Agent Results</span>
                <span className="font-mono">{stats.tables.agent_results.total.toLocaleString()}</span>
              </div>
            </div>

            {stats.estimated_cleanup > 0 && (
              <div className="px-2.5 py-1.5 rounded-lg bg-amber-500/10 border border-amber-500/20 text-[10px] text-amber-400 flex items-center gap-1.5">
                <Clock className="h-3 w-3" />
                {stats.estimated_cleanup} records eligible for cleanup
              </div>
            )}

            {lastResult && (
              <div className="px-2.5 py-1.5 rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-[10px] text-emerald-400">
                Cleaned: {lastResult.total_deleted} records
                ({lastResult.cdr_records_deleted} CDRs, {lastResult.alerts_deleted} alerts, {lastResult.metrics_deleted} metrics)
              </div>
            )}
          </>
        ) : null}
      </CardContent>
    </Card>
  );
}
