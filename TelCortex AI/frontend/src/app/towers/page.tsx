"use client";

import { useEffect, useState } from "react";
import { Truck, User, Clock } from "lucide-react";
import TowerMap from "@/components/dashboard/TowerMap";
import SLAReport from "@/components/dashboard/SLAReport";
import { useDashboardContext } from "@/contexts/DashboardContext";
import { apiFetch } from "@/lib/utils";

interface TowerDispatch {
  id: number;
  technician_name: string;
  technician_id: string;
  dispatch_type: string;
  status: string;
  priority: string;
  estimated_arrival: string | null;
}

interface DispatchSummary {
  active: number;
  technicians_busy: number;
  technicians_total: number;
}

export default function TowersPage() {
  const { refreshKey } = useDashboardContext();
  const [dispatchSummary, setDispatchSummary] = useState<DispatchSummary | null>(null);
  const [recentDispatches, setRecentDispatches] = useState<TowerDispatch[]>([]);

  useEffect(() => {
    apiFetch<DispatchSummary>("/api/dispatch/summary")
      .then((res) => setDispatchSummary(res.data))
      .catch(() => {});
    apiFetch<{ items: TowerDispatch[] }>("/api/dispatch/?status=dispatched&per_page=5")
      .then((res) => setRecentDispatches(res.data?.items || []))
      .catch(() => {});
  }, [refreshKey]);

  return (
    <div className="max-w-[1600px] mx-auto space-y-5">
      <div>
        <h2 className="text-lg font-semibold text-foreground">Tower Infrastructure</h2>
        <p className="text-xs text-muted-foreground">Cell tower health monitoring, SLA compliance, and field dispatches</p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <TowerMap refreshKey={refreshKey} />
        <SLAReport refreshKey={refreshKey} />
      </div>

      {/* Active field dispatches */}
      {(dispatchSummary?.active ?? 0) > 0 && (
        <div className="glass rounded-xl p-4 border border-border/30">
          <div className="flex items-center gap-2 mb-3">
            <Truck className="h-4 w-4 text-blue-400" />
            <h3 className="text-sm font-semibold text-foreground">Active Field Dispatches</h3>
            <span className="text-[10px] px-2 py-0.5 rounded-full bg-blue-500/10 text-blue-400 border border-blue-500/30 font-semibold">
              {dispatchSummary?.active || 0} active
            </span>
            <span className="text-[10px] text-muted-foreground ml-auto">
              {dispatchSummary?.technicians_busy}/{dispatchSummary?.technicians_total} technicians deployed
            </span>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-2">
            {recentDispatches.map((d) => (
              <div key={d.id} className="flex items-center gap-3 p-2.5 rounded-lg bg-muted/20 border border-border/20">
                <div className="p-1.5 rounded-lg bg-blue-500/10 border border-blue-500/20">
                  <Truck className="h-3 w-3 text-blue-400" />
                </div>
                <div className="min-w-0 flex-1">
                  <p className="text-[12px] font-medium text-foreground truncate capitalize">
                    {d.dispatch_type.replace(/_/g, " ")}
                  </p>
                  <div className="flex items-center gap-2 text-[10px] text-muted-foreground">
                    <User className="h-2.5 w-2.5" />
                    <span>{d.technician_name}</span>
                    {d.estimated_arrival && (
                      <>
                        <Clock className="h-2.5 w-2.5 ml-1" />
                        <span>ETA: {new Date(d.estimated_arrival).toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" })}</span>
                      </>
                    )}
                  </div>
                </div>
                <span className={`text-[9px] font-semibold px-2 py-0.5 rounded-full border ${
                  d.priority === "P1" ? "text-red-400 bg-red-500/10 border-red-500/30" : "text-yellow-400 bg-yellow-500/10 border-yellow-500/30"
                }`}>
                  {d.priority}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
