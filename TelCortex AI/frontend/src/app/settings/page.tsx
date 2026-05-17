"use client";

import AgentConfig from "@/components/dashboard/AgentConfig";
import CDRUpload from "@/components/dashboard/CDRUpload";
import { useSocketContext } from "@/contexts/SocketContext";
import { useDashboardContext } from "@/contexts/DashboardContext";

export default function SettingsPage() {
  const { connected, batchProgress, streamState } = useSocketContext();
  const { stats, refreshKey, triggerRefresh } = useDashboardContext();

  return (
    <div className="max-w-[1200px] mx-auto space-y-5">
      <div>
        <h2 className="text-lg font-semibold text-foreground">Settings</h2>
        <p className="text-xs text-muted-foreground">Agent configuration, data management, and system info</p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <AgentConfig refreshKey={refreshKey} />
        <div className="space-y-5">
          <CDRUpload batchProgress={batchProgress} streamState={streamState} onDataGenerated={triggerRefresh} />
          <SystemInfoCard
            connected={connected}
            totalRecords={stats?.total_records ?? 0}
            totalAnalyses={stats?.total_analyses ?? 0}
          />
        </div>
      </div>
    </div>
  );
}

function SystemInfoCard({
  connected,
  totalRecords,
  totalAnalyses,
}: {
  connected: boolean;
  totalRecords: number;
  totalAnalyses: number;
}) {
  return (
    <div className="glass rounded-xl p-4 space-y-3">
      <h3 className="text-sm font-medium text-foreground flex items-center gap-2">
        <span className="w-2 h-2 rounded-full bg-teal-400" />
        System Info
      </h3>
      <div className="space-y-2 text-xs">
        {[
          ["WebSocket", connected ? "Connected" : "Disconnected", connected ? "text-emerald-400" : "text-red-400"],
          ["AI Engine", "Groq / Rule-based", "text-foreground"],
          ["Agents", "5 active", "text-foreground"],
          ["DB Records", totalRecords.toLocaleString(), "text-foreground"],
          ["Analyses", totalAnalyses.toLocaleString(), "text-foreground"],
        ].map(([label, val, color]) => (
          <div key={label} className="flex justify-between">
            <span className="text-muted-foreground">{label}</span>
            <span className={color as string}>{val}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
