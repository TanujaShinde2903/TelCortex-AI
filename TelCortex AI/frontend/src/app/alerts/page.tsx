"use client";

import { useState } from "react";
import { AlertTriangle, LayoutList, Table2 } from "lucide-react";
import AlertsFeed from "@/components/dashboard/AlertsFeed";
import AlertsTable from "@/components/dashboard/AlertsTable";
import AlertDetail from "@/components/dashboard/AlertDetail";
import { useSocketContext } from "@/contexts/SocketContext";
import { useDashboardContext } from "@/contexts/DashboardContext";

interface AlertItem {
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
  feedback_at?: string | null;
  metadata?: Record<string, unknown>;
  correlation_id?: string | null;
}

export default function AlertsPage() {
  const { alerts } = useSocketContext();
  const { refreshKey } = useDashboardContext();
  const [selectedAlert, setSelectedAlert] = useState<AlertItem | null>(null);
  const [view, setView] = useState<"table" | "cards">("table");

  return (
    <div className="max-w-[1400px] mx-auto space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-semibold text-foreground flex items-center gap-2">
            <AlertTriangle className="h-5 w-5 text-amber-400" />
            Active Alerts
          </h2>
          <p className="text-xs text-muted-foreground">Issues detected by AI agents requiring attention</p>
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

      {view === "table" ? (
        <div className="glass rounded-xl p-4">
          <AlertsTable
            liveAlerts={alerts}
            refreshKey={refreshKey}
            onAlertClick={(alert) => setSelectedAlert(alert as AlertItem)}
          />
        </div>
      ) : (
        <AlertsFeed
          liveAlerts={alerts}
          refreshKey={refreshKey}
          onAlertClick={(alert) => setSelectedAlert(alert as AlertItem)}
        />
      )}

      <AlertDetail
        alert={selectedAlert}
        open={!!selectedAlert}
        onClose={() => setSelectedAlert(null)}
        onUpdate={() => setSelectedAlert(null)}
      />
    </div>
  );
}
