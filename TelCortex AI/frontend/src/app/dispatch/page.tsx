"use client";

import { useEffect, useState, useCallback } from "react";
import Link from "next/link";
import {
  Truck, Clock, MapPin, User, CheckCircle2, XCircle,
  Navigation, Wrench, Loader2, RefreshCw, AlertTriangle,
  Link2, Radio, Filter,
} from "lucide-react";
import { apiFetch } from "@/lib/utils";
import { useDashboardContext } from "@/contexts/DashboardContext";

interface Dispatch {
  id: number;
  action_id: number | null;
  technician_name: string;
  technician_id: string;
  tower_id: string | null;
  dispatch_type: string;
  status: string;
  priority: string;
  estimated_arrival: string | null;
  actual_arrival: string | null;
  completion_notes: string | null;
  created_at: string;
  completed_at: string | null;
}

interface Summary {
  total: number;
  active: number;
  by_status: Record<string, number>;
  by_type: Record<string, number>;
  avg_resolution_minutes: number;
  technicians_busy: number;
  technicians_total: number;
}

const STATUS_CONFIG: Record<string, { color: string; icon: typeof Truck; label: string }> = {
  dispatched: { color: "text-blue-400 bg-blue-500/10 border-blue-500/30", icon: Truck, label: "Dispatched" },
  en_route: { color: "text-amber-400 bg-amber-500/10 border-amber-500/30", icon: Navigation, label: "En Route" },
  on_site: { color: "text-teal-400 bg-teal-500/10 border-teal-500/30", icon: Wrench, label: "On Site" },
  completed: { color: "text-emerald-400 bg-emerald-500/10 border-emerald-500/30", icon: CheckCircle2, label: "Completed" },
  cancelled: { color: "text-red-400 bg-red-500/10 border-red-500/30", icon: XCircle, label: "Cancelled" },
};

const PRIORITY_COLORS: Record<string, string> = {
  P1: "text-red-400 bg-red-500/10 border-red-500/30",
  P2: "text-orange-400 bg-orange-500/10 border-orange-500/30",
  P3: "text-yellow-400 bg-yellow-500/10 border-yellow-500/30",
  P4: "text-green-400 bg-green-500/10 border-green-500/30",
};

export default function DispatchPage() {
  const { refreshKey } = useDashboardContext();
  const [dispatches, setDispatches] = useState<Dispatch[]>([]);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState<string>("");
  const [incidentsOnly, setIncidentsOnly] = useState(false);
  const [updating, setUpdating] = useState<number | null>(null);

  const fetchData = useCallback(async () => {
    try {
      const [dispRes, sumRes] = await Promise.all([
        apiFetch<{ items: Dispatch[] }>(`/api/dispatch/${filter ? `?status=${filter}` : ""}`),
        apiFetch<Summary>("/api/dispatch/summary"),
      ]);
      setDispatches(dispRes.data.items || []);
      setSummary(sumRes.data);
    } catch { /* ignore */ } finally {
      setLoading(false);
    }
  }, [filter]);

  useEffect(() => { fetchData(); }, [fetchData, refreshKey]);

  const updateStatus = async (id: number, status: string) => {
    setUpdating(id);
    try {
      await apiFetch(`/api/dispatch/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ status }),
      });
      await fetchData();
    } catch { /* ignore */ } finally {
      setUpdating(null);
    }
  };

  const formatTime = (iso: string | null) => {
    if (!iso) return "—";
    const d = new Date(iso);
    return d.toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
  };

  const fromIncidentsCount = dispatches.filter((d) => d.action_id !== null).length;
  const visibleDispatches = incidentsOnly
    ? dispatches.filter((d) => d.action_id !== null)
    : dispatches;

  return (
    <div className="max-w-[1600px] mx-auto space-y-5">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-semibold text-foreground flex items-center gap-2">
            <Truck className="h-5 w-5 text-teal-400" />
            Technician Tracker
          </h2>
          <p className="text-xs text-muted-foreground">
            Track field dispatches linked to resolved alerts and tickets
          </p>
        </div>
        <button
          onClick={fetchData}
          className="flex items-center gap-1.5 text-[11px] px-3 py-1.5 rounded-lg border border-border/30 text-muted-foreground hover:text-foreground hover:bg-muted/40 transition-colors"
        >
          <RefreshCw className="h-3 w-3" />
          Refresh
        </button>
      </div>

      {/* Summary cards */}
      {summary && (
        <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
          <SummaryCard label="Active Dispatches" value={summary.active} accent="from-blue-500/20 to-blue-500/5" color="text-blue-400" />
          <SummaryCard label="Total Dispatches" value={summary.total} accent="from-teal-500/20 to-teal-500/5" color="text-teal-400" />
          <SummaryCard label="Avg Resolution" value={`${summary.avg_resolution_minutes}m`} accent="from-violet-500/20 to-violet-500/5" color="text-violet-400" />
          <SummaryCard label="Technicians Busy" value={`${summary.technicians_busy}/${summary.technicians_total}`} accent="from-amber-500/20 to-amber-500/5" color="text-amber-400" />
          <SummaryCard label="From Incidents" value={fromIncidentsCount} accent="from-red-500/20 to-red-500/5" color="text-red-400" />
        </div>
      )}

      {/* Info banner — explains incident linkage */}
      <div className="flex items-start gap-3 rounded-xl border border-teal-500/20 bg-teal-500/5 px-4 py-3">
        <Link2 className="h-4 w-4 text-teal-400 mt-0.5 shrink-0" />
        <div className="space-y-0.5">
          <p className="text-[12px] font-semibold text-teal-300">
            Dispatches are auto-created when a "Dispatch Field Tech" action is executed on an alert or ticket.
          </p>
          <p className="text-[11px] text-muted-foreground">
            Cards marked with <span className="text-amber-400 font-medium">Via Action</span> were triggered from an incident.
            Use the <span className="font-medium text-foreground">Incidents Only</span> filter to focus on those.
          </p>
        </div>
      </div>

      {/* Filters */}
      <div className="flex items-center gap-2 flex-wrap">
        {["", "dispatched", "en_route", "on_site", "completed", "cancelled"].map((s) => (
          <button
            key={s}
            onClick={() => setFilter(s)}
            className={`text-[11px] px-3 py-1.5 rounded-lg border transition-colors ${
              filter === s
                ? "border-teal-500/30 bg-teal-500/10 text-teal-400"
                : "border-border/30 text-muted-foreground hover:text-foreground hover:bg-muted/40"
            }`}
          >
            {s ? STATUS_CONFIG[s]?.label || s : "All"}
          </button>
        ))}

        <div className="h-4 w-px bg-border/40" />

        <button
          onClick={() => setIncidentsOnly((v) => !v)}
          className={`flex items-center gap-1.5 text-[11px] px-3 py-1.5 rounded-lg border transition-colors ${
            incidentsOnly
              ? "border-amber-500/40 bg-amber-500/10 text-amber-400"
              : "border-border/30 text-muted-foreground hover:text-foreground hover:bg-muted/40"
          }`}
        >
          <Filter className="h-3 w-3" />
          Incidents Only
          {fromIncidentsCount > 0 && (
            <span className={`text-[9px] font-bold px-1.5 py-0.5 rounded-full ${
              incidentsOnly ? "bg-amber-500/20 text-amber-300" : "bg-muted text-muted-foreground"
            }`}>
              {fromIncidentsCount}
            </span>
          )}
        </button>
      </div>

      {/* Dispatch list */}
      {loading ? (
        <div className="flex items-center justify-center py-16">
          <Loader2 className="h-6 w-6 text-teal-400 animate-spin" />
        </div>
      ) : visibleDispatches.length === 0 ? (
        <div className="text-center py-16 text-muted-foreground">
          <Truck className="h-10 w-10 mx-auto mb-3 opacity-30" />
          <p className="text-sm">
            {incidentsOnly ? "No incident-linked dispatches found" : "No dispatches found"}
          </p>
          <p className="text-xs mt-1">
            {incidentsOnly
              ? "Dispatches are linked to incidents when a 'Dispatch Field Tech' action is triggered from an alert or ticket"
              : "Dispatches are auto-created when maintenance or reroute actions are executed"}
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
          {visibleDispatches.map((d) => {
            const cfg = STATUS_CONFIG[d.status] || STATUS_CONFIG.dispatched;
            const Icon = cfg.icon;
            const isIncidentLinked = d.action_id !== null;

            return (
              <div
                key={d.id}
                className={`glass rounded-xl p-4 space-y-3 border transition-colors ${
                  isIncidentLinked
                    ? "border-amber-500/25 hover:border-amber-500/40"
                    : "border-border/30 hover:border-border/50"
                }`}
              >
                {/* Card header */}
                <div className="flex items-start justify-between">
                  <div className="flex items-center gap-2">
                    <div className={`p-1.5 rounded-lg border ${cfg.color}`}>
                      <Icon className="h-4 w-4" />
                    </div>
                    <div>
                      <p className="text-[13px] font-medium text-foreground capitalize">
                        {d.dispatch_type.replace(/_/g, " ")}
                      </p>
                      <p className="text-[10px] text-muted-foreground">Dispatch #{d.id}</p>
                    </div>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <span className={`text-[10px] font-semibold px-2 py-0.5 rounded-full border ${PRIORITY_COLORS[d.priority] || ""}`}>
                      {d.priority}
                    </span>
                  </div>
                </div>

                {/* Incident linkage badge */}
                {isIncidentLinked ? (
                  <Link
                    href="/alerts"
                    className="flex items-center gap-1.5 text-[10px] font-semibold text-amber-400 bg-amber-500/10 border border-amber-500/20 rounded-lg px-2.5 py-1.5 hover:bg-amber-500/20 transition-colors w-fit"
                    title="View linked alerts"
                  >
                    <AlertTriangle className="h-3 w-3" />
                    Via Action #{d.action_id} · View Alert
                  </Link>
                ) : (
                  <span className="flex items-center gap-1.5 text-[10px] text-muted-foreground bg-muted/30 border border-border/20 rounded-lg px-2.5 py-1.5 w-fit">
                    <Radio className="h-3 w-3" />
                    Direct Dispatch
                  </span>
                )}

                {/* Details */}
                <div className="space-y-1.5">
                  <div className="flex items-center gap-2 text-[12px]">
                    <User className="h-3 w-3 text-muted-foreground" />
                    <span className="text-foreground">{d.technician_name}</span>
                    <span className="text-muted-foreground">({d.technician_id})</span>
                  </div>
                  {d.tower_id && (
                    <div className="flex items-center gap-2 text-[12px]">
                      <MapPin className="h-3 w-3 text-muted-foreground" />
                      <span className="text-foreground">Tower {d.tower_id}</span>
                    </div>
                  )}
                  <div className="flex items-center gap-2 text-[12px]">
                    <Clock className="h-3 w-3 text-muted-foreground" />
                    <span className="text-muted-foreground">Created: {formatTime(d.created_at)}</span>
                  </div>
                  {d.estimated_arrival && (
                    <div className="flex items-center gap-2 text-[12px]">
                      <Navigation className="h-3 w-3 text-muted-foreground" />
                      <span className="text-muted-foreground">ETA: {formatTime(d.estimated_arrival)}</span>
                    </div>
                  )}
                  {d.completion_notes && (
                    <p className="text-[11px] text-muted-foreground mt-1 italic">{d.completion_notes}</p>
                  )}
                </div>

                {/* Status badge + action buttons */}
                <div className="flex items-center justify-between">
                  <span className={`text-[10px] font-semibold px-2.5 py-1 rounded-full border ${cfg.color}`}>
                    {cfg.label}
                  </span>

                  {!["completed", "cancelled"].includes(d.status) && (
                    <div className="flex items-center gap-1.5">
                      {d.status === "dispatched" && (
                        <button
                          onClick={() => updateStatus(d.id, "en_route")}
                          disabled={updating === d.id}
                          className="text-[10px] px-2 py-1 rounded-md bg-amber-500/10 text-amber-400 border border-amber-500/20 hover:bg-amber-500/20 transition-colors"
                        >
                          {updating === d.id ? <Loader2 className="h-3 w-3 animate-spin" /> : "En Route"}
                        </button>
                      )}
                      {d.status === "en_route" && (
                        <button
                          onClick={() => updateStatus(d.id, "on_site")}
                          disabled={updating === d.id}
                          className="text-[10px] px-2 py-1 rounded-md bg-teal-500/10 text-teal-400 border border-teal-500/20 hover:bg-teal-500/20 transition-colors"
                        >
                          {updating === d.id ? <Loader2 className="h-3 w-3 animate-spin" /> : "Arrived"}
                        </button>
                      )}
                      {d.status === "on_site" && (
                        <button
                          onClick={() => updateStatus(d.id, "completed")}
                          disabled={updating === d.id}
                          className="text-[10px] px-2 py-1 rounded-md bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 hover:bg-emerald-500/20 transition-colors"
                        >
                          {updating === d.id ? <Loader2 className="h-3 w-3 animate-spin" /> : "Complete"}
                        </button>
                      )}
                      <button
                        onClick={() => updateStatus(d.id, "cancelled")}
                        disabled={updating === d.id}
                        className="text-[10px] px-2 py-1 rounded-md bg-red-500/10 text-red-400 border border-red-500/20 hover:bg-red-500/20 transition-colors"
                      >
                        Cancel
                      </button>
                    </div>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

function SummaryCard({
  label,
  value,
  accent,
  color,
}: {
  label: string;
  value: string | number;
  accent: string;
  color: string;
}) {
  return (
    <div className={`glass rounded-xl p-4 bg-gradient-to-br ${accent}`}>
      <p className="text-[11px] text-muted-foreground font-medium">{label}</p>
      <p className={`text-2xl font-bold mt-1 ${color}`}>{value}</p>
    </div>
  );
}
