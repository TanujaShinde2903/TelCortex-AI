"use client";

import { useState } from "react";
import { BarChart3, Database } from "lucide-react";
import MetricsCharts from "@/components/dashboard/MetricsCharts";
import AgentStatusCards from "@/components/dashboard/AgentStatusCards";
import CDRTable from "@/components/dashboard/CDRTable";
import CDRDetail from "@/components/dashboard/CDRDetail";
import TimeRangeSelector from "@/components/ui/time-range-selector";
import { useDashboardContext } from "@/contexts/DashboardContext";

export default function AnalyticsPage() {
  const { refreshKey } = useDashboardContext();
  const [timeRange, setTimeRange] = useState<number | null>(null);
  const [selectedCDRId, setSelectedCDRId] = useState<number | null>(null);

  return (
    <div className="max-w-[1600px] mx-auto space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-foreground flex items-center gap-2">
            <BarChart3 className="h-5 w-5 text-teal-400" />
            Analytics
          </h2>
          <p className="text-xs text-muted-foreground">Network health, risk distribution, and agent performance</p>
        </div>
        <TimeRangeSelector value={timeRange} onChange={setTimeRange} />
      </div>

      <AgentStatusCards refreshKey={refreshKey} />
      <MetricsCharts refreshKey={refreshKey} timeRangeHours={timeRange} />

      <div className="space-y-3">
        <div className="flex items-center gap-2">
          <Database className="h-4 w-4 text-teal-400" />
          <h3 className="text-sm font-semibold">CDR Records</h3>
        </div>
        <div className="glass rounded-xl p-4">
          <CDRTable
            refreshKey={refreshKey}
            onCDRClick={(cdr) => setSelectedCDRId((cdr as unknown as { id: number }).id)}
          />
        </div>
      </div>

      <CDRDetail
        cdrId={selectedCDRId}
        open={!!selectedCDRId}
        onClose={() => setSelectedCDRId(null)}
      />
    </div>
  );
}
