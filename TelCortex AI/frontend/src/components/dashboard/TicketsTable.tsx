"use client";

import { useEffect, useState, useMemo, useCallback } from "react";
import { createColumnHelper } from "@tanstack/react-table";
import { Ticket, CheckCircle2, Clock, Loader2, Shield, Wifi, DollarSign, Activity } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import DataTable from "@/components/ui/data-table";
import { useApi } from "@/hooks/useApi";
import { API_URL } from "@/lib/utils";
import type { TicketEvent } from "@/hooks/useSocket";
import { toast } from "sonner";

interface TicketRow {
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
  items: TicketRow[];
  total: number;
  page: number;
  pages: number;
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
  P1: "text-red-400 bg-red-500/15 border-red-500/30",
  P2: "text-orange-400 bg-orange-500/15 border-orange-500/30",
  P3: "text-yellow-400 bg-yellow-500/15 border-yellow-500/30",
  P4: "text-blue-400 bg-blue-500/15 border-blue-500/30",
};

const statusColors: Record<string, string> = {
  open: "bg-red-500/20 text-red-300",
  in_progress: "bg-amber-500/20 text-amber-300",
  resolved: "bg-emerald-500/20 text-emerald-300",
  closed: "bg-muted text-muted-foreground",
};

const priorityOrder: Record<string, number> = { P1: 0, P2: 1, P3: 2, P4: 3 };

function timeAgo(dateStr: string): string {
  const diff = Date.now() - new Date(dateStr).getTime();
  const mins = Math.floor(diff / 60000);
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins}m ago`;
  const hours = Math.floor(mins / 60);
  if (hours < 24) return `${hours}h ago`;
  return `${Math.floor(hours / 24)}d ago`;
}

const col = createColumnHelper<TicketRow>();

interface TicketsTableProps {
  liveTickets: TicketEvent[];
  refreshKey: number;
  onTicketClick?: (ticket: TicketRow) => void;
}

export default function TicketsTable({ liveTickets, refreshKey, onTicketClick }: TicketsTableProps) {
  const { data, loading, execute } = useApi<TicketsResponse>();
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [priorityFilter, setPriorityFilter] = useState<string>("all");
  const [teamFilter, setTeamFilter] = useState<string>("all");
  const [resolving, setResolving] = useState<Set<number>>(new Set());

  useEffect(() => { execute("/api/tickets?per_page=200"); }, [execute, refreshKey]);

  useEffect(() => {
    if (liveTickets.length > 0) execute("/api/tickets?per_page=200");
  }, [liveTickets, execute]);

  const handleResolve = useCallback(async (id: number) => {
    setResolving((s) => new Set(s).add(id));
    try {
      const res = await fetch(`${API_URL}/api/tickets/${id}/resolve`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ notes: "Resolved from table" }),
      });
      if (res.ok) {
        toast.success("Ticket resolved");
        execute("/api/tickets?per_page=200");
      }
    } catch {
      toast.error("Failed to resolve");
    } finally {
      setResolving((s) => { const n = new Set(s); n.delete(id); return n; });
    }
  }, [execute]);

  const columns = useMemo(() => [
    col.accessor("ticket_number", {
      header: "Ticket #",
      size: 100,
      cell: ({ getValue }) => <span className="font-mono font-semibold text-foreground">{getValue()}</span>,
    }),
    col.accessor("priority", {
      header: "Priority",
      size: 70,
      sortingFn: (a, b) => (priorityOrder[a.original.priority] ?? 9) - (priorityOrder[b.original.priority] ?? 9),
      cell: ({ getValue }) => {
        const p = getValue();
        return (
          <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-semibold border ${priorityColors[p] || ""}`}>
            {p}
          </span>
        );
      },
    }),
    col.accessor("title", {
      header: "Title",
      size: 280,
      cell: ({ getValue }) => <p className="font-medium truncate max-w-[260px]">{getValue()}</p>,
    }),
    col.accessor("assigned_team", {
      header: "Team",
      size: 120,
      cell: ({ getValue }) => {
        const team = getValue();
        const Icon = teamIcons[team] || Ticket;
        return (
          <div className="flex items-center gap-1.5">
            <Icon className="h-3.5 w-3.5 text-muted-foreground" />
            <span>{teamLabels[team] || team}</span>
          </div>
        );
      },
    }),
    col.accessor("status", {
      header: "Status",
      size: 100,
      cell: ({ getValue }) => {
        const s = getValue();
        return (
          <Badge className={`${statusColors[s] || ""} text-[10px]`}>{s.replace("_", " ")}</Badge>
        );
      },
    }),
    col.accessor("created_at", {
      header: "Created",
      size: 90,
      cell: ({ getValue }) => (
        <span className="text-muted-foreground flex items-center gap-1">
          <Clock className="h-3 w-3" />
          {timeAgo(getValue())}
        </span>
      ),
    }),
    col.display({
      id: "actions",
      header: "Actions",
      size: 90,
      cell: ({ row }) => {
        const ticket = row.original;
        if (ticket.status === "resolved" || ticket.status === "closed") {
          return <span className="text-muted-foreground/50 text-[10px]">Done</span>;
        }
        return (
          <div onClick={(e) => e.stopPropagation()}>
            <button
              onClick={() => handleResolve(ticket.id)}
              disabled={resolving.has(ticket.id)}
              className="h-6 px-2 text-[10px] rounded-md bg-emerald-500/10 text-emerald-400 hover:bg-emerald-500/20 border border-emerald-500/20 transition-colors disabled:opacity-40"
            >
              {resolving.has(ticket.id) ? <Loader2 className="h-3 w-3 animate-spin" /> : "Resolve"}
            </button>
          </div>
        );
      },
    }),
  ], [resolving, handleResolve]);

  const tickets = data?.items || [];

  const filtered = useMemo(() => {
    let result = tickets;
    if (statusFilter !== "all") result = result.filter((t) => t.status === statusFilter);
    if (priorityFilter !== "all") result = result.filter((t) => t.priority === priorityFilter);
    if (teamFilter !== "all") result = result.filter((t) => t.assigned_team === teamFilter);
    return result;
  }, [tickets, statusFilter, priorityFilter, teamFilter]);

  const teams = useMemo(() => Array.from(new Set(tickets.map((t) => t.assigned_team))), [tickets]);

  const filterToolbar = (
    <>
      <select
        value={statusFilter}
        onChange={(e) => setStatusFilter(e.target.value)}
        className="h-8 px-2.5 text-xs rounded-lg border border-border/50 bg-muted/30 text-foreground focus:outline-none focus:ring-1 focus:ring-primary/40"
      >
        <option value="all">All Status</option>
        <option value="open">Open</option>
        <option value="in_progress">In Progress</option>
        <option value="resolved">Resolved</option>
        <option value="closed">Closed</option>
      </select>
      <select
        value={priorityFilter}
        onChange={(e) => setPriorityFilter(e.target.value)}
        className="h-8 px-2.5 text-xs rounded-lg border border-border/50 bg-muted/30 text-foreground focus:outline-none focus:ring-1 focus:ring-primary/40"
      >
        <option value="all">All Priority</option>
        <option value="P1">P1 — Critical</option>
        <option value="P2">P2 — High</option>
        <option value="P3">P3 — Medium</option>
        <option value="P4">P4 — Low</option>
      </select>
      <select
        value={teamFilter}
        onChange={(e) => setTeamFilter(e.target.value)}
        className="h-8 px-2.5 text-xs rounded-lg border border-border/50 bg-muted/30 text-foreground focus:outline-none focus:ring-1 focus:ring-primary/40"
      >
        <option value="all">All Teams</option>
        {teams.map((t) => (
          <option key={t} value={t}>{teamLabels[t] || t}</option>
        ))}
      </select>
    </>
  );

  return (
    <DataTable
      columns={columns}
      data={filtered}
      loading={loading && !data}
      emptyMessage="No tickets found"
      emptyIcon={<CheckCircle2 className="h-8 w-8 opacity-30" />}
      enableSelection
      toolbar={filterToolbar}
      onRowClick={onTicketClick}
    />
  );
}
