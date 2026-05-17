"use client";

import { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, Clock, Shield, Wifi, DollarSign, Activity, UserMinus, Link2, TrendingUp, ThumbsUp, ThumbsDown, Users } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Skeleton } from "@/components/ui/skeleton";
import { severityColor, API_URL } from "@/lib/utils";
import { useApi } from "@/hooks/useApi";
import type { AlertEvent } from "@/hooks/useSocket";
import { toast } from "sonner";

interface AlertData {
  id: number;
  agent_type: string;
  severity: string;
  title: string;
  description: string;
  cdr_id: number;
  is_resolved: boolean;
  created_at: string;
  correlation_id?: string | null;
  feedback?: string | null;
  feedback_by?: string | null;
  metadata?: {
    correlation_rule?: string;
    correlated_agents?: string[];
    boosted_risk?: number;
    trend_type?: string;
    impacted_subscribers?: number;
    tower_id?: string;
    fraud_type?: string;
    [key: string]: unknown;
  };
}

interface AlertSummary {
  by_severity: Record<string, number>;
  by_agent: Record<string, number>;
  total_active: number;
  total_resolved: number;
  recent: AlertData[];
}

const agentIcons: Record<string, React.ElementType> = {
  fraud_detection: Shield,
  network_anomaly: Wifi,
  revenue_leakage: DollarSign,
  qos_monitor: Activity,
  churn_prediction: UserMinus,
  correlation_engine: Link2,
  timeseries_analyzer: TrendingUp,
};

function timeAgo(dateStr: string): string {
  const diff = Date.now() - new Date(dateStr).getTime();
  const mins = Math.floor(diff / 60000);
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins}m ago`;
  const hours = Math.floor(mins / 60);
  if (hours < 24) return `${hours}h ago`;
  return `${Math.floor(hours / 24)}d ago`;
}

interface AlertsFeedProps {
  liveAlerts: AlertEvent[];
  refreshKey: number;
  onAlertClick?: (alert: AlertData) => void;
}

export default function AlertsFeed({ liveAlerts, refreshKey, onAlertClick }: AlertsFeedProps) {
  const { data, loading, execute } = useApi<AlertSummary>();
  const [resolving, setResolving] = useState<number | null>(null);
  const [feedbacking, setFeedbacking] = useState<number | null>(null);

  useEffect(() => {
    execute("/api/alerts/summary");
  }, [execute, refreshKey]);

  useEffect(() => {
    if (liveAlerts.length > 0) {
      const latest = liveAlerts[0];
      if (latest.alert?.title) {
        toast.error(latest.alert.title, {
          description: `${latest.alert.severity.toUpperCase()} — ${latest.alert.agent_type.replace("_", " ")}`,
        });
      } else if (latest.type === "new_alerts_batch" && latest.count) {
        toast.error(`${latest.count} new alert${latest.count !== 1 ? "s" : ""} detected`, {
          description: "Review the alerts panel for details",
        });
      }
      execute("/api/alerts/summary");
    }
  }, [liveAlerts, execute]);

  const handleResolve = async (alertId: number) => {
    setResolving(alertId);
    try {
      await fetch(`${API_URL}/api/alerts/${alertId}/resolve`, {
        method: "POST",
      });
      execute("/api/alerts/summary");
      toast.success("Alert resolved");
    } catch {
      toast.error("Failed to resolve alert");
    } finally {
      setResolving(null);
    }
  };

  const handleFeedback = async (alertId: number, feedback: "true_positive" | "false_positive") => {
    setFeedbacking(alertId);
    try {
      await fetch(`${API_URL}/api/alerts/${alertId}/feedback`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ feedback }),
      });
      execute("/api/alerts/summary");
      toast.success(feedback === "true_positive" ? "Confirmed as true positive" : "Marked as false positive");
    } catch {
      toast.error("Failed to submit feedback");
    } finally {
      setFeedbacking(null);
    }
  };

  if (loading && !data) {
    return (
      <Card className="glass h-full">
        <CardHeader className="pb-3">
          <Skeleton className="h-5 w-24" />
        </CardHeader>
        <CardContent>
          <div className="space-y-3">
            {Array.from({ length: 4 }).map((_, i) => (
              <Skeleton key={i} className="h-16 w-full" />
            ))}
          </div>
        </CardContent>
      </Card>
    );
  }

  const alerts = data?.recent || [];

  return (
    <Card className="glass h-full flex flex-col">
      <CardHeader className="pb-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 text-amber-400" />
            <div>
              <CardTitle className="text-sm font-medium">Active Alerts</CardTitle>
              <p className="text-[10px] text-muted-foreground">Issues requiring attention</p>
            </div>
          </div>
          <div className="flex gap-1.5">
            {data && (
              <>
                {(data.by_severity.critical || 0) > 0 && (
                  <Badge variant="critical">{data.by_severity.critical} Critical</Badge>
                )}
                {(data.by_severity.high || 0) > 0 && (
                  <Badge variant="warning">{data.by_severity.high} High</Badge>
                )}
              </>
            )}
          </div>
        </div>
      </CardHeader>

      <CardContent className="flex-1 min-h-0">
        {alerts.length === 0 ? (
          <div className="flex flex-col items-center justify-center h-48 text-muted-foreground">
            <CheckCircle2 className="h-10 w-10 mb-3 opacity-30" />
            <p className="text-sm">No active alerts</p>
            <p className="text-xs mt-1">System operating normally</p>
          </div>
        ) : (
          <ScrollArea className="h-80">
            <div className="space-y-2 pr-3">
              {alerts.map((alert) => {
                const isCorrelated = alert.agent_type === "correlation_engine";
                const isTrend = alert.agent_type === "timeseries_analyzer";
                const Icon = agentIcons[alert.agent_type] || AlertTriangle;
                const correlatedAgents = alert.metadata?.correlated_agents || [];
                const trendType = alert.metadata?.trend_type as string | undefined;

                let cardClass = severityColor(alert.severity);
                let iconClass = "";
                if (isCorrelated) {
                  cardClass = "bg-purple-500/10 border-purple-500/30 text-purple-300";
                  iconClass = "text-purple-400";
                } else if (isTrend) {
                  cardClass = "bg-orange-500/10 border-orange-500/30 text-orange-300";
                  iconClass = "text-orange-400";
                }

                return (
                  <div
                    key={alert.id}
                    className={`rounded-lg border p-3 transition-colors ${cardClass} ${onAlertClick ? "cursor-pointer hover:brightness-110" : ""}`}
                    onClick={() => onAlertClick?.(alert)}
                  >
                    <div className="flex items-start gap-2">
                      <Icon className={`h-4 w-4 mt-0.5 shrink-0 ${iconClass}`} />
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center justify-between gap-2">
                          <p className="text-sm font-medium truncate">{alert.title}</p>
                          <div className="flex gap-1 shrink-0">
                            {isCorrelated && (
                              <Badge className="bg-purple-500/20 text-purple-300 text-[9px] px-1.5 py-0">
                                <Link2 className="h-2.5 w-2.5 mr-0.5" />
                                Linked
                              </Badge>
                            )}
                            {isTrend && (
                              <Badge className="bg-orange-500/20 text-orange-300 text-[9px] px-1.5 py-0">
                                <TrendingUp className="h-2.5 w-2.5 mr-0.5" />
                                {trendType ? trendType.replace(/_/g, " ") : "Trend"}
                              </Badge>
                            )}
                            <Badge variant={alert.severity === "critical" ? "critical" : "warning"} className="text-[10px]">
                              {alert.severity}
                            </Badge>
                          </div>
                        </div>
                        {isCorrelated && correlatedAgents.length > 0 && (
                          <div className="flex gap-1 mt-1 flex-wrap">
                            {correlatedAgents.map((a: string) => (
                              <span key={a} className="text-[9px] bg-purple-500/15 text-purple-300 rounded px-1.5 py-0.5">
                                {a.replace("_", " ")}
                              </span>
                            ))}
                          </div>
                        )}
                        <div className="flex items-center gap-2 mt-1.5 flex-wrap">
                          <span className="text-[10px] text-muted-foreground flex items-center gap-1">
                            <Clock className="h-3 w-3" />
                            {timeAgo(alert.created_at)}
                          </span>
                          <span className="text-[10px] text-muted-foreground">
                            CDR #{alert.cdr_id}
                          </span>
                          {alert.metadata?.impacted_subscribers !== undefined && (
                            <span
                              className={`text-[10px] flex items-center gap-1 font-semibold rounded px-1.5 py-0.5 ${
                                (alert.metadata.impacted_subscribers ?? 0) >= 100
                                  ? "bg-red-500/20 text-red-300"
                                  : (alert.metadata.impacted_subscribers ?? 0) >= 10
                                  ? "bg-amber-500/20 text-amber-300"
                                  : "bg-muted/40 text-muted-foreground"
                              }`}
                              title="Subscribers affected by this incident"
                            >
                              <Users className="h-3 w-3" />
                              {alert.metadata.impacted_subscribers} affected
                            </span>
                          )}
                          {alert.metadata?.tower_id && (
                            <span className="text-[10px] text-muted-foreground">
                              {String(alert.metadata.tower_id)}
                            </span>
                          )}
                        </div>
                      </div>
                      <div className="flex flex-col gap-1 shrink-0">
                        {!alert.is_resolved && (
                          <Button
                            size="sm"
                            variant="ghost"
                            className="h-6 px-2 text-[10px]"
                            onClick={() => handleResolve(alert.id)}
                            disabled={resolving === alert.id}
                          >
                            {resolving === alert.id ? "..." : "Resolve"}
                          </Button>
                        )}
                        {alert.feedback ? (
                          <Badge className={`text-[9px] px-1.5 py-0 ${
                            alert.feedback === "true_positive"
                              ? "bg-emerald-500/20 text-emerald-300"
                              : "bg-red-500/20 text-red-300"
                          }`}>
                            {alert.feedback === "true_positive" ? "Confirmed" : "Disputed"}
                          </Badge>
                        ) : (
                          <div className="flex gap-0.5">
                            <Button
                              size="sm"
                              variant="ghost"
                              className="h-5 w-5 p-0 text-emerald-400 hover:text-emerald-300 hover:bg-emerald-500/10"
                              onClick={() => handleFeedback(alert.id, "true_positive")}
                              disabled={feedbacking === alert.id}
                              title="True positive"
                            >
                              <ThumbsUp className="h-3 w-3" />
                            </Button>
                            <Button
                              size="sm"
                              variant="ghost"
                              className="h-5 w-5 p-0 text-red-400 hover:text-red-300 hover:bg-red-500/10"
                              onClick={() => handleFeedback(alert.id, "false_positive")}
                              disabled={feedbacking === alert.id}
                              title="False positive"
                            >
                              <ThumbsDown className="h-3 w-3" />
                            </Button>
                          </div>
                        )}
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          </ScrollArea>
        )}
      </CardContent>
    </Card>
  );
}
