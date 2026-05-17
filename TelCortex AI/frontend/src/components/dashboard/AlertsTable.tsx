"use client";

import { useEffect, useState, useMemo, useCallback } from "react";
import { createColumnHelper } from "@tanstack/react-table";
import {
  AlertTriangle, CheckCircle2, Shield, Wifi, DollarSign, Activity,
  UserMinus, ThumbsUp, ThumbsDown, ChevronDown, ChevronRight, Loader2,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import DataTable from "@/components/ui/data-table";
import { useApi } from "@/hooks/useApi";
import { API_URL, severityColor } from "@/lib/utils";
import type { AlertEvent } from "@/hooks/useSocket";
import { toast } from "sonner";

interface AlertRow {
  id: number;
  agent_type: string;
  severity: string;
  title: string;
  description: string;
  cdr_id: number;
  is_resolved: boolean;
  created_at: string;
  resolved_at?: string | null;
  feedback?: string | null;
  feedback_by?: string | null;
  metadata?: Record<string, unknown>;
}

interface AlertSummary {
  by_severity: Record<string, number>;
  by_agent: Record<string, number>;
  total_active: number;
  total_resolved: number;
  recent: AlertRow[];
}

const agentIcons: Record<string, React.ElementType> = {
  fraud_detection: Shield,
  network_anomaly: Wifi,
  revenue_leakage: DollarSign,
  qos_monitor: Activity,
  churn_prediction: UserMinus,
};

const agentLabels: Record<string, string> = {
  fraud_detection: "Fraud",
  network_anomaly: "Network",
  revenue_leakage: "Revenue",
  qos_monitor: "QoS",
  churn_prediction: "Churn",
};

const severityOrder: Record<string, number> = { critical: 0, high: 1, medium: 2, low: 3 };

const col = createColumnHelper<AlertRow>();

function SeverityBadge({ severity }: { severity: string }) {
  const cls = severityColor(severity);
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-semibold border ${cls}`}>
      {severity}
    </span>
  );
}

function timeAgo(dateStr: string): string {
  const diff = Date.now() - new Date(dateStr).getTime();
  const mins = Math.floor(diff / 60000);
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins}m ago`;
  const hours = Math.floor(mins / 60);
  if (hours < 24) return `${hours}h ago`;
  return `${Math.floor(hours / 24)}d ago`;
}

interface AlertsTableProps {
  liveAlerts: AlertEvent[];
  refreshKey: number;
  onAlertClick?: (alert: AlertRow) => void;
}

export default function AlertsTable({ liveAlerts, refreshKey, onAlertClick }: AlertsTableProps) {
  const { data, loading, execute } = useApi<AlertSummary>();
  const [severityFilter, setSeverityFilter] = useState<string>("all");
  const [agentFilter, setAgentFilter] = useState<string>("all");
  const [resolving, setResolving] = useState<Set<number>>(new Set());
  const [feedbacking, setFeedbacking] = useState<Set<number>>(new Set());
  const [expanded, setExpanded] = useState<Set<number>>(new Set());

  useEffect(() => { execute("/api/alerts/summary"); }, [execute, refreshKey]);

  useEffect(() => {
    if (liveAlerts.length > 0) execute("/api/alerts/summary");
  }, [liveAlerts, execute]);

  const handleResolve = useCallback(async (alertId: number) => {
    setResolving((s) => new Set(s).add(alertId));
    try {
      await fetch(`${API_URL}/api/alerts/${alertId}/resolve`, { method: "POST" });
      execute("/api/alerts/summary");
      toast.success("Alert resolved");
    } catch {
      toast.error("Failed to resolve");
    } finally {
      setResolving((s) => { const n = new Set(s); n.delete(alertId); return n; });
    }
  }, [execute]);

  const handleFeedback = useCallback(async (alertId: number, fb: "true_positive" | "false_positive") => {
    setFeedbacking((s) => new Set(s).add(alertId));
    try {
      await fetch(`${API_URL}/api/alerts/${alertId}/feedback`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ feedback: fb }),
      });
      execute("/api/alerts/summary");
      toast.success(fb === "true_positive" ? "Confirmed" : "Disputed");
    } catch {
      toast.error("Failed to submit feedback");
    } finally {
      setFeedbacking((s) => { const n = new Set(s); n.delete(alertId); return n; });
    }
  }, [execute]);

  const handleBulkResolve = useCallback(async (ids: number[]) => {
    const promises = ids.map((id) =>
      fetch(`${API_URL}/api/alerts/${id}/resolve`, { method: "POST" }).catch(() => null)
    );
    await Promise.all(promises);
    execute("/api/alerts/summary");
    toast.success(`${ids.length} alerts resolved`);
  }, [execute]);

  const toggleExpand = useCallback((id: number) => {
    setExpanded((s) => {
      const n = new Set(s);
      n.has(id) ? n.delete(id) : n.add(id);
      return n;
    });
  }, []);

  const columns = useMemo(() => [
    col.display({
      id: "expand",
      size: 32,
      cell: ({ row }) => (
        <button
          onClick={(e) => { e.stopPropagation(); toggleExpand(row.original.id); }}
          className="p-0.5 rounded hover:bg-muted/40 transition-colors"
        >
          {expanded.has(row.original.id) ? (
            <ChevronDown className="h-3.5 w-3.5 text-muted-foreground" />
          ) : (
            <ChevronRight className="h-3.5 w-3.5 text-muted-foreground" />
          )}
        </button>
      ),
    }),
    col.accessor("severity", {
      header: "Severity",
      size: 90,
      sortingFn: (rowA, rowB) =>
        (severityOrder[rowA.original.severity] ?? 9) - (severityOrder[rowB.original.severity] ?? 9),
      cell: ({ getValue }) => <SeverityBadge severity={getValue()} />,
    }),
    col.accessor("agent_type", {
      header: "Agent",
      size: 100,
      cell: ({ getValue }) => {
        const agent = getValue();
        const Icon = agentIcons[agent] || AlertTriangle;
        return (
          <div className="flex items-center gap-1.5">
            <Icon className="h-3.5 w-3.5 text-muted-foreground" />
            <span>{agentLabels[agent] || agent}</span>
          </div>
        );
      },
    }),
    col.accessor("title", {
      header: "Title",
      size: 300,
      cell: ({ getValue, row }) => (
        <div>
          <p className="font-medium truncate max-w-[280px]">{getValue()}</p>
          {expanded.has(row.original.id) && row.original.description && (
            <p className="text-[10px] text-muted-foreground mt-1 whitespace-pre-wrap max-w-[400px]">
              {row.original.description}
            </p>
          )}
        </div>
      ),
    }),
    col.accessor("cdr_id", {
      header: "CDR",
      size: 70,
      cell: ({ getValue }) => <span className="font-mono text-muted-foreground">#{getValue()}</span>,
    }),
    col.accessor("created_at", {
      header: "Created",
      size: 90,
      cell: ({ getValue }) => <span className="text-muted-foreground">{timeAgo(getValue())}</span>,
    }),
    col.accessor("is_resolved", {
      header: "Status",
      size: 80,
      cell: ({ getValue }) => getValue() ? (
        <Badge className="bg-emerald-500/20 text-emerald-300 text-[10px]">Resolved</Badge>
      ) : (
        <Badge className="bg-amber-500/20 text-amber-300 text-[10px]">Active</Badge>
      ),
    }),
    col.accessor("feedback", {
      header: "Feedback",
      size: 90,
      cell: ({ getValue }) => {
        const fb = getValue();
        if (!fb) return <span className="text-muted-foreground/50">—</span>;
        return fb === "true_positive" ? (
          <Badge className="bg-emerald-500/20 text-emerald-300 text-[9px]">Confirmed</Badge>
        ) : (
          <Badge className="bg-red-500/20 text-red-300 text-[9px]">Disputed</Badge>
        );
      },
    }),
    col.display({
      id: "actions",
      header: "Actions",
      size: 120,
      cell: ({ row }) => {
        const alert = row.original;
        return (
          <div className="flex items-center gap-1" onClick={(e) => e.stopPropagation()}>
            {!alert.is_resolved && (
              <button
                onClick={() => handleResolve(alert.id)}
                disabled={resolving.has(alert.id)}
                className="h-6 px-2 text-[10px] rounded-md bg-emerald-500/10 text-emerald-400 hover:bg-emerald-500/20 border border-emerald-500/20 transition-colors disabled:opacity-40"
              >
                {resolving.has(alert.id) ? <Loader2 className="h-3 w-3 animate-spin" /> : "Resolve"}
              </button>
            )}
            {!alert.feedback && (
              <>
                <button
                  onClick={() => handleFeedback(alert.id, "true_positive")}
                  disabled={feedbacking.has(alert.id)}
                  className="h-6 w-6 rounded-md flex items-center justify-center text-emerald-400 hover:bg-emerald-500/10 transition-colors disabled:opacity-40"
                  title="True positive"
                >
                  <ThumbsUp className="h-3 w-3" />
                </button>
                <button
                  onClick={() => handleFeedback(alert.id, "false_positive")}
                  disabled={feedbacking.has(alert.id)}
                  className="h-6 w-6 rounded-md flex items-center justify-center text-red-400 hover:bg-red-500/10 transition-colors disabled:opacity-40"
                  title="False positive"
                >
                  <ThumbsDown className="h-3 w-3" />
                </button>
              </>
            )}
          </div>
        );
      },
    }),
  ], [expanded, resolving, feedbacking, toggleExpand, handleResolve, handleFeedback]);

  const alerts = data?.recent || [];

  const filtered = useMemo(() => {
    let result = alerts;
    if (severityFilter !== "all") result = result.filter((a) => a.severity === severityFilter);
    if (agentFilter !== "all") result = result.filter((a) => a.agent_type === agentFilter);
    return result;
  }, [alerts, severityFilter, agentFilter]);

  const agentTypes = useMemo(() => Array.from(new Set(alerts.map((a) => a.agent_type))), [alerts]);

  const filterToolbar = (
    <>
      <select
        value={severityFilter}
        onChange={(e) => setSeverityFilter(e.target.value)}
        className="h-8 px-2.5 text-xs rounded-lg border border-border/50 bg-muted/30 text-foreground focus:outline-none focus:ring-1 focus:ring-primary/40"
      >
        <option value="all">All Severity</option>
        <option value="critical">Critical</option>
        <option value="high">High</option>
        <option value="medium">Medium</option>
        <option value="low">Low</option>
      </select>
      <select
        value={agentFilter}
        onChange={(e) => setAgentFilter(e.target.value)}
        className="h-8 px-2.5 text-xs rounded-lg border border-border/50 bg-muted/30 text-foreground focus:outline-none focus:ring-1 focus:ring-primary/40"
      >
        <option value="all">All Agents</option>
        {agentTypes.map((a) => (
          <option key={a} value={a}>{agentLabels[a] || a}</option>
        ))}
      </select>
    </>
  );

  return (
    <DataTable
      columns={columns}
      data={filtered}
      loading={loading && !data}
      emptyMessage="No alerts found"
      emptyIcon={<CheckCircle2 className="h-8 w-8 opacity-30" />}
      enableSelection
      toolbar={filterToolbar}
      onRowClick={onAlertClick}
    />
  );
}
