"use client";

import { useEffect, useState } from "react";
import { Ticket, LayoutList, Table2, Clock, Timer, AlertTriangle } from "lucide-react";
import TicketsFeed from "@/components/dashboard/TicketsFeed";
import TicketsTable from "@/components/dashboard/TicketsTable";
import TicketDetail from "@/components/dashboard/TicketDetail";
import { useSocketContext } from "@/contexts/SocketContext";
import { useDashboardContext } from "@/contexts/DashboardContext";
import { API_URL } from "@/lib/utils";

interface TicketItem {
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

interface TicketStats {
  total: number;
  open: number;
  avg_mtta_minutes: number | null;
  avg_mttr_minutes: number | null;
  sla_breach_count: number;
  sla_breaches_by_priority: Record<string, number>;
  tickets_in_window: number;
  hours: number;
}

function formatMinutes(mins: number | null): string {
  if (mins === null || mins === undefined) return "—";
  if (mins < 60) return `${Math.round(mins)}m`;
  const h = Math.floor(mins / 60);
  const m = Math.round(mins % 60);
  return m > 0 ? `${h}h ${m}m` : `${h}h`;
}

export default function TicketsPage() {
  const { tickets } = useSocketContext();
  const { refreshKey } = useDashboardContext();
  const [selectedTicket, setSelectedTicket] = useState<TicketItem | null>(null);
  const [view, setView] = useState<"table" | "cards">("table");
  const [stats, setStats] = useState<TicketStats | null>(null);

  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      try {
        const res = await fetch(`${API_URL}/api/tickets/stats?hours=24`);
        const json = await res.json();
        if (!cancelled) setStats(json.data ?? null);
      } catch { /* swallow */ }
    };
    load();
    const interval = setInterval(load, 30000);
    return () => {
      cancelled = true;
      clearInterval(interval);
    };
  }, [refreshKey, tickets.length]);

  return (
    <div className="max-w-[1400px] mx-auto space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-semibold text-foreground flex items-center gap-2">
            <Ticket className="h-5 w-5 text-cyan-400" />
            Tickets
          </h2>
          <p className="text-xs text-muted-foreground">Auto-created from high-severity alerts for team action</p>
        </div>
        <div className="flex items-center rounded-lg border border-border/40 bg-muted/20 p-0.5">
          <button
            onClick={() => setView("table")}
            className={`p-1.5 rounded-md transition-colors ${
              view === "table" ? "bg-primary/20 text-primary" : "text-muted-foreground hover:text-foreground"
            }`}
            title="Table view"
          >
            <Table2 className="h-4 w-4" />
          </button>
          <button
            onClick={() => setView("cards")}
            className={`p-1.5 rounded-md transition-colors ${
              view === "cards" ? "bg-primary/20 text-primary" : "text-muted-foreground hover:text-foreground"
            }`}
            title="Card view"
          >
            <LayoutList className="h-4 w-4" />
          </button>
        </div>
      </div>

      {/* SLA KPI Cards: Avg MTTA, Avg MTTR, SLA Breaches */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
        <SLAKPICard
          icon={<Clock className="h-4 w-4" />}
          label="Avg MTTA (24h)"
          value={formatMinutes(stats?.avg_mtta_minutes ?? null)}
          sub="Mean Time To Acknowledge"
          targetText="P1 target: 5m · P2: 15m · P3: 1h"
          tone={
            stats?.avg_mtta_minutes == null
              ? "neutral"
              : stats.avg_mtta_minutes <= 15
              ? "good"
              : stats.avg_mtta_minutes <= 60
              ? "warn"
              : "bad"
          }
        />
        <SLAKPICard
          icon={<Timer className="h-4 w-4" />}
          label="Avg MTTR (24h)"
          value={formatMinutes(stats?.avg_mttr_minutes ?? null)}
          sub="Mean Time To Resolve"
          targetText="P1 target: 2h · P2: 4h · P3: 8h"
          tone={
            stats?.avg_mttr_minutes == null
              ? "neutral"
              : stats.avg_mttr_minutes <= 120
              ? "good"
              : stats.avg_mttr_minutes <= 240
              ? "warn"
              : "bad"
          }
        />
        <SLAKPICard
          icon={<AlertTriangle className="h-4 w-4" />}
          label="SLA Breaches (24h)"
          value={(stats?.sla_breach_count ?? 0).toString()}
          sub={`${stats?.tickets_in_window ?? 0} tickets in window`}
          targetText="Industry target: < 5%"
          tone={
            stats == null
              ? "neutral"
              : stats.sla_breach_count === 0
              ? "good"
              : stats.sla_breach_count <= 3
              ? "warn"
              : "bad"
          }
        />
      </div>

      {view === "table" ? (
        <div className="glass rounded-xl p-4">
          <TicketsTable
            liveTickets={tickets}
            refreshKey={refreshKey}
            onTicketClick={(ticket) => setSelectedTicket(ticket as TicketItem)}
          />
        </div>
      ) : (
        <TicketsFeed
          liveTickets={tickets}
          refreshKey={refreshKey}
          onTicketClick={(ticket) => setSelectedTicket(ticket as TicketItem)}
        />
      )}

      <TicketDetail
        ticket={selectedTicket}
        open={!!selectedTicket}
        onClose={() => setSelectedTicket(null)}
        onUpdate={() => setSelectedTicket(null)}
      />
    </div>
  );
}

function SLAKPICard({
  icon,
  label,
  value,
  sub,
  targetText,
  tone,
}: {
  icon: React.ReactNode;
  label: string;
  value: string;
  sub: string;
  targetText: string;
  tone: "good" | "warn" | "bad" | "neutral";
}) {
  const colors = {
    good: { bg: "from-emerald-500/15 to-emerald-500/5", border: "border-emerald-500/30", icon: "text-emerald-400", value: "text-emerald-400" },
    warn: { bg: "from-amber-500/15 to-amber-500/5", border: "border-amber-500/30", icon: "text-amber-400", value: "text-amber-400" },
    bad: { bg: "from-red-500/15 to-red-500/5", border: "border-red-500/30", icon: "text-red-400", value: "text-red-400" },
    neutral: { bg: "from-muted/15 to-muted/5", border: "border-border/30", icon: "text-muted-foreground", value: "text-foreground" },
  }[tone];

  return (
    <div className={`rounded-xl border bg-gradient-to-br ${colors.bg} ${colors.border} p-4`}>
      <div className="flex items-center justify-between mb-2">
        <div className="flex items-center gap-2">
          <span className={colors.icon}>{icon}</span>
          <p className="text-[11px] font-semibold text-foreground/80">{label}</p>
        </div>
      </div>
      <p className={`text-2xl font-bold tabular-nums ${colors.value}`}>{value}</p>
      <p className="text-[10px] text-muted-foreground mt-0.5">{sub}</p>
      <p className="text-[9px] text-muted-foreground/70 mt-1.5 italic">{targetText}</p>
    </div>
  );
}
