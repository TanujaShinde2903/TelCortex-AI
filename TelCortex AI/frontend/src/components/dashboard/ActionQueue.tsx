"use client";

import { useEffect, useState } from "react";
import {
  Zap, ShieldBan, PhoneOff, ArrowRightLeft, PauseCircle,
  Wrench, Gift, Check, X, Clock, CheckCircle2,
} from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Skeleton } from "@/components/ui/skeleton";
import { useApi } from "@/hooks/useApi";
import { toast } from "sonner";
import { API_URL } from "@/lib/utils";

interface ActionData {
  id: number;
  alert_id: number;
  action_type: string;
  status: string;
  auto_approved: boolean;
  details: {
    description?: string;
    label?: string;
    team?: string;
    risk_score?: number;
    [key: string]: unknown;
  };
  approved_by: string | null;
  executed_at: string | null;
  created_at: string;
}

interface ActionListResponse {
  items: ActionData[];
  total: number;
  page: number;
  per_page: number;
  pages: number;
}

interface ActionStats {
  by_status: Record<string, number>;
  by_type: Record<string, number>;
  pending_count: number;
  auto_approved_count: number;
  total: number;
}

const actionIcons: Record<string, React.ElementType> = {
  block_sim: ShieldBan,
  block_number: PhoneOff,
  reroute_traffic: ArrowRightLeft,
  hold_billing: PauseCircle,
  schedule_maintenance: Wrench,
  offer_retention: Gift,
  escalate_priority: Zap,
};

const actionColors: Record<string, string> = {
  block_sim: "text-red-400 bg-red-500/10 border-red-500/30",
  block_number: "text-red-400 bg-red-500/10 border-red-500/30",
  reroute_traffic: "text-amber-400 bg-amber-500/10 border-amber-500/30",
  hold_billing: "text-yellow-400 bg-yellow-500/10 border-yellow-500/30",
  schedule_maintenance: "text-blue-400 bg-blue-500/10 border-blue-500/30",
  offer_retention: "text-emerald-400 bg-emerald-500/10 border-emerald-500/30",
  escalate_priority: "text-orange-400 bg-orange-500/10 border-orange-500/30",
};

const statusBadge: Record<string, { label: string; class: string }> = {
  pending_approval: { label: "Pending", class: "bg-amber-500/20 text-amber-300 animate-pulse" },
  approved: { label: "Approved", class: "bg-blue-500/20 text-blue-300" },
  executed: { label: "Executed", class: "bg-emerald-500/20 text-emerald-300" },
  rejected: { label: "Rejected", class: "bg-red-500/20 text-red-300" },
  failed: { label: "Failed", class: "bg-red-500/20 text-red-300" },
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

interface ActionQueueProps {
  refreshKey: number;
}

export default function ActionQueue({ refreshKey }: ActionQueueProps) {
  const listApi = useApi<ActionListResponse>();
  const statsApi = useApi<ActionStats>();
  const [acting, setActing] = useState<number | null>(null);

  useEffect(() => {
    listApi.execute("/api/actions?per_page=20");
    statsApi.execute("/api/actions/stats");
  }, [refreshKey]); // eslint-disable-line react-hooks/exhaustive-deps

  const handleApprove = async (id: number) => {
    setActing(id);
    try {
      await fetch(`${API_URL}/api/actions/${id}/approve`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({}) });
      toast.success("Action approved and executed");
      listApi.execute("/api/actions?per_page=20");
      statsApi.execute("/api/actions/stats");
    } catch {
      toast.error("Failed to approve action");
    } finally {
      setActing(null);
    }
  };

  const handleReject = async (id: number) => {
    setActing(id);
    try {
      await fetch(`${API_URL}/api/actions/${id}/reject`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({}) });
      toast.info("Action rejected");
      listApi.execute("/api/actions?per_page=20");
      statsApi.execute("/api/actions/stats");
    } catch {
      toast.error("Failed to reject action");
    } finally {
      setActing(null);
    }
  };

  if (listApi.loading && !listApi.data) {
    return (
      <Card className="glass h-full">
        <CardHeader className="pb-3"><Skeleton className="h-5 w-32" /></CardHeader>
        <CardContent>
          <div className="space-y-3">
            {Array.from({ length: 3 }).map((_, i) => <Skeleton key={i} className="h-14 w-full" />)}
          </div>
        </CardContent>
      </Card>
    );
  }

  const actions = listApi.data?.items || [];
  const pending = statsApi.data?.pending_count || 0;
  const totalExecuted = statsApi.data?.by_status?.executed || 0;
  const autoCount = statsApi.data?.auto_approved_count || 0;
  const hasError = listApi.error && !listApi.data;

  return (
    <Card className="glass h-full flex flex-col">
      <CardHeader className="pb-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Zap className="h-4 w-4 text-cyan-400" />
            <div>
              <CardTitle className="text-sm font-medium">Remediation Actions</CardTitle>
              <p className="text-[10px] text-muted-foreground">Auto & manual response actions</p>
            </div>
          </div>
          <div className="flex gap-1.5">
            {pending > 0 && (
              <Badge className="bg-amber-500/20 text-amber-300 animate-pulse text-[10px]">
                {pending} pending
              </Badge>
            )}
            {totalExecuted > 0 && (
              <Badge className="bg-emerald-500/20 text-emerald-300 text-[10px]">
                {totalExecuted} executed
              </Badge>
            )}
          </div>
        </div>
      </CardHeader>

      <CardContent className="flex-1 min-h-0">
        {hasError ? (
          <div className="flex flex-col items-center justify-center h-48 text-muted-foreground">
            <X className="h-10 w-10 mb-3 text-red-400/40" />
            <p className="text-sm text-red-400">Cannot load actions</p>
            <p className="text-xs mt-1">{listApi.error}</p>
            <Button variant="ghost" size="sm" className="mt-3 text-xs" onClick={() => { listApi.execute("/api/actions?per_page=20"); statsApi.execute("/api/actions/stats"); }}>
              Retry
            </Button>
          </div>
        ) : actions.length === 0 ? (
          <div className="flex flex-col items-center justify-center h-48 text-muted-foreground">
            <CheckCircle2 className="h-10 w-10 mb-3 opacity-30" />
            <p className="text-sm">No remediation actions</p>
            <p className="text-xs mt-1">Actions are auto-created from high-severity alerts</p>
          </div>
        ) : (
          <ScrollArea className="h-80">
            <div className="space-y-2 pr-3">
              {actions.map((action) => {
                const Icon = actionIcons[action.action_type] || Zap;
                const colors = actionColors[action.action_type] || "text-muted-foreground bg-muted border-border";
                const sb = statusBadge[action.status] || { label: action.status, class: "bg-muted text-muted-foreground" };
                const isPending = action.status === "pending_approval";

                return (
                  <div key={action.id} className={`rounded-lg border p-3 transition-colors ${colors}`}>
                    <div className="flex items-start gap-2">
                      <Icon className="h-4 w-4 mt-0.5 shrink-0" />
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center justify-between gap-2">
                          <p className="text-sm font-medium truncate">
                            {action.details?.label || action.action_type.replace(/_/g, " ")}
                          </p>
                          <div className="flex gap-1 shrink-0">
                            {action.auto_approved && (
                              <Badge className="bg-cyan-500/20 text-cyan-300 text-[9px] px-1.5 py-0">Auto</Badge>
                            )}
                            <Badge className={`${sb.class} text-[9px] px-1.5 py-0`}>{sb.label}</Badge>
                          </div>
                        </div>
                        <p className="text-[10px] text-muted-foreground mt-0.5 truncate">
                          {action.details?.description || `Alert #${action.alert_id}`}
                        </p>
                        <div className="flex items-center gap-2 mt-1.5">
                          <span className="text-[10px] text-muted-foreground flex items-center gap-1">
                            <Clock className="h-3 w-3" />
                            {timeAgo(action.created_at)}
                          </span>
                          {action.details?.team && (
                            <span className="text-[10px] text-muted-foreground">
                              {(action.details.team as string).replace(/_/g, " ")}
                            </span>
                          )}
                        </div>
                      </div>
                      {isPending && (
                        <div className="flex gap-1 shrink-0">
                          <Button
                            size="sm"
                            variant="ghost"
                            className="h-6 w-6 p-0 text-emerald-400 hover:text-emerald-300 hover:bg-emerald-500/10"
                            onClick={() => handleApprove(action.id)}
                            disabled={acting === action.id}
                            title="Approve"
                          >
                            <Check className="h-3.5 w-3.5" />
                          </Button>
                          <Button
                            size="sm"
                            variant="ghost"
                            className="h-6 w-6 p-0 text-red-400 hover:text-red-300 hover:bg-red-500/10"
                            onClick={() => handleReject(action.id)}
                            disabled={acting === action.id}
                            title="Reject"
                          >
                            <X className="h-3.5 w-3.5" />
                          </Button>
                        </div>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          </ScrollArea>
        )}

        {(autoCount > 0 || totalExecuted > 0) && (
          <div className="mt-3 pt-3 border-t border-border/30 flex gap-4 text-[10px] text-muted-foreground">
            <span>Auto-approved: <strong className="text-cyan-400">{autoCount}</strong></span>
            <span>Executed: <strong className="text-emerald-400">{totalExecuted}</strong></span>
            <span>Pending: <strong className="text-amber-400">{pending}</strong></span>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
