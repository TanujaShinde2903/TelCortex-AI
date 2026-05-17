"use client";

import { useEffect, useState } from "react";
import { Ticket, CheckCircle2, Clock, Loader2, Shield, Wifi, DollarSign, Activity, UserMinus } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Skeleton } from "@/components/ui/skeleton";
import { useApi } from "@/hooks/useApi";
import { API_URL } from "@/lib/utils";
import type { TicketEvent } from "@/hooks/useSocket";
import { toast } from "sonner";

interface TicketData {
  id: number;
  ticket_number: string;
  title: string;
  assigned_team: string;
  priority: string;
  status: string;
  resolution_notes: string | null;
  created_at: string;
  resolved_at: string | null;
}

interface TicketsResponse {
  items: TicketData[];
  total: number;
  page: number;
  pages: number;
}

interface TicketStats {
  total: number;
  open: number;
  by_status: Record<string, number>;
  by_priority: Record<string, number>;
  by_team: Record<string, number>;
}

const teamLabels: Record<string, string> = {
  network_ops: "Network Ops",
  fraud_team: "Fraud Team",
  revenue_assurance: "Revenue",
  qos_team: "QoS Team",
};

const teamIcons: Record<string, React.ElementType> = {
  network_ops: Wifi,
  fraud_team: Shield,
  revenue_assurance: DollarSign,
  qos_team: Activity,
};

const priorityColors: Record<string, string> = {
  P1: "text-red-400 bg-red-500/10 border-red-500/30",
  P2: "text-orange-400 bg-orange-500/10 border-orange-500/30",
  P3: "text-yellow-400 bg-yellow-500/10 border-yellow-500/30",
  P4: "text-blue-400 bg-blue-500/10 border-blue-500/30",
};

const statusColors: Record<string, string> = {
  open: "bg-red-500/20 text-red-300",
  in_progress: "bg-amber-500/20 text-amber-300",
  resolved: "bg-emerald-500/20 text-emerald-300",
  closed: "bg-muted text-muted-foreground",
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

interface TicketsFeedProps {
  liveTickets: TicketEvent[];
  refreshKey: number;
  onTicketClick?: (ticket: TicketData) => void;
}

export default function TicketsFeed({ liveTickets, refreshKey, onTicketClick }: TicketsFeedProps) {
  const ticketsApi = useApi<TicketsResponse>();
  const statsApi = useApi<TicketStats>();
  const [resolving, setResolving] = useState<number | null>(null);

  useEffect(() => {
    ticketsApi.execute("/api/tickets?per_page=20&status=open");
    statsApi.execute("/api/tickets/stats");
  }, [refreshKey]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (liveTickets.length > 0) {
      const latest = liveTickets[0];
      if (latest.type === "ticket_created" && latest.ticket) {
        toast.info(`Ticket ${latest.ticket.ticket_number} created`, {
          description: `${latest.ticket.priority} — ${teamLabels[latest.ticket.assigned_team] || latest.ticket.assigned_team}`,
        });
      } else if (latest.type === "tickets_batch" && latest.count) {
        toast.info(`${latest.count} new ticket${latest.count !== 1 ? "s" : ""} created`);
      }
      ticketsApi.execute("/api/tickets?per_page=20&status=open");
      statsApi.execute("/api/tickets/stats");
    }
  }, [liveTickets]); // eslint-disable-line react-hooks/exhaustive-deps

  const handleResolve = async (ticketId: number) => {
    setResolving(ticketId);
    try {
      const res = await fetch(`${API_URL}/api/tickets/${ticketId}/resolve`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ notes: "Resolved from dashboard" }),
      });
      if (res.ok) {
        toast.success("Ticket resolved");
        ticketsApi.execute("/api/tickets?per_page=20&status=open");
        statsApi.execute("/api/tickets/stats");
      } else {
        toast.error("Failed to resolve ticket");
      }
    } catch {
      toast.error("Failed to resolve ticket");
    } finally {
      setResolving(null);
    }
  };

  if (ticketsApi.loading && !ticketsApi.data) {
    return (
      <Card className="glass h-full">
        <CardHeader className="pb-3">
          <Skeleton className="h-5 w-24" />
        </CardHeader>
        <CardContent>
          <div className="space-y-3">
            {Array.from({ length: 3 }).map((_, i) => (
              <Skeleton key={i} className="h-16 w-full" />
            ))}
          </div>
        </CardContent>
      </Card>
    );
  }

  const tickets = ticketsApi.data?.items || [];
  const stats = statsApi.data;

  return (
    <Card className="glass h-full flex flex-col">
      <CardHeader className="pb-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Ticket className="h-4 w-4 text-cyan-400" />
            <div>
              <CardTitle className="text-sm font-medium">Tickets</CardTitle>
              <p className="text-[10px] text-muted-foreground">Auto-created from critical alerts</p>
            </div>
          </div>
          <div className="flex gap-1.5">
            {stats && stats.open > 0 && (
              <Badge className="bg-amber-500/20 text-amber-300 text-[10px]">
                {stats.open} open
              </Badge>
            )}
            {stats && (stats.by_priority?.P1 || 0) > 0 && (
              <Badge className="bg-red-500/20 text-red-300 text-[10px]">
                {stats.by_priority.P1} P1
              </Badge>
            )}
          </div>
        </div>
      </CardHeader>

      <CardContent className="flex-1 min-h-0">
        {tickets.length === 0 ? (
          <div className="flex flex-col items-center justify-center h-48 text-muted-foreground">
            <CheckCircle2 className="h-10 w-10 mb-3 opacity-30" />
            <p className="text-sm">No open tickets</p>
            <p className="text-xs mt-1">Tickets are auto-created from high-severity alerts</p>
          </div>
        ) : (
          <ScrollArea className="h-80">
            <div className="space-y-2 pr-3">
              {tickets.map((ticket) => {
                const TeamIcon = teamIcons[ticket.assigned_team] || Ticket;
                const pColor = priorityColors[ticket.priority] || priorityColors.P4;
                const sColor = statusColors[ticket.status] || statusColors.open;

                return (
                  <div
                    key={ticket.id}
                    className={`rounded-lg border p-3 transition-colors ${pColor} ${onTicketClick ? "cursor-pointer hover:brightness-110" : ""}`}
                    onClick={() => onTicketClick?.(ticket)}
                  >
                    <div className="flex items-start gap-2">
                      <TeamIcon className="h-4 w-4 mt-0.5 shrink-0" />
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center gap-2 mb-1">
                          <span className="text-[10px] font-mono font-bold opacity-70">
                            {ticket.ticket_number}
                          </span>
                          <Badge className={`${sColor} text-[9px] px-1.5 py-0`}>
                            {ticket.status.replace("_", " ")}
                          </Badge>
                          <Badge className={`${pColor} text-[9px] px-1.5 py-0`}>
                            {ticket.priority}
                          </Badge>
                        </div>
                        <p className="text-xs font-medium truncate">{ticket.title}</p>
                        <div className="flex items-center gap-2 mt-1">
                          <span className="text-[10px] text-muted-foreground">
                            {teamLabels[ticket.assigned_team] || ticket.assigned_team}
                          </span>
                          <span className="text-[10px] text-muted-foreground flex items-center gap-0.5">
                            <Clock className="h-2.5 w-2.5" />
                            {timeAgo(ticket.created_at)}
                          </span>
                        </div>
                      </div>
                      {ticket.status !== "resolved" && ticket.status !== "closed" && (
                        <Button
                          size="sm"
                          variant="ghost"
                          className="h-6 px-2 text-[10px] shrink-0"
                          onClick={() => handleResolve(ticket.id)}
                          disabled={resolving === ticket.id}
                        >
                          {resolving === ticket.id ? (
                            <Loader2 className="h-3 w-3 animate-spin" />
                          ) : (
                            "Resolve"
                          )}
                        </Button>
                      )}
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
