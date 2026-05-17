"use client";

import { useEffect } from "react";
import { TrendingUp, TrendingDown, BarChart3, ShieldAlert, Headphones, Minus, CheckCircle2 } from "lucide-react";
import { LineChart, Line, ResponsiveContainer } from "recharts";
import AgentStatusCards from "@/components/dashboard/AgentStatusCards";
import MetricsCharts from "@/components/dashboard/MetricsCharts";
import CDRUpload from "@/components/dashboard/CDRUpload";
import LiveActivityFeed from "@/components/dashboard/LiveActivityFeed";
import TelecomKPIBar from "@/components/dashboard/TelecomKPIBar";
import LiveAutomationFeed from "@/components/dashboard/LiveAutomationFeed";
import ImpactLedger from "@/components/dashboard/ImpactLedger";
import { useSocketContext } from "@/contexts/SocketContext";
import { useDashboardContext } from "@/contexts/DashboardContext";
import { useApi } from "@/hooks/useApi";

interface TrendData {
  current: { records: number; avg_risk: number; avg_quality: number; alerts: number };
  previous: { records: number; avg_risk: number; avg_quality: number; alerts: number };
  changes: {
    total_records_change_pct: number;
    risk_score_change: number;
    quality_change: number;
    alert_count_change: number;
  };
  sparklines: {
    records: number[];
    risk: number[];
    quality: number[];
    alerts: number[];
  };
}

interface AutoResolvedData {
  auto_resolved_count: number;
  hours: number;
}

export default function DashboardPage() {
  const { agentEvents, batchProgress, streamState } = useSocketContext();
  const { stats, refreshKey, triggerRefresh } = useDashboardContext();
  const trendApi = useApi<TrendData>();
  const autoResolvedApi = useApi<AutoResolvedData>();

  useEffect(() => {
    trendApi.execute("/api/metrics/dashboard/trend?hours=24");
    autoResolvedApi.execute("/api/alerts/auto-resolved-count?hours=24");
  }, [refreshKey]); // eslint-disable-line react-hooks/exhaustive-deps

  const totalRecords = stats?.total_records || 0;
  const changes = trendApi.data?.changes;
  const sparklines = trendApi.data?.sparklines;
  const autoResolvedCount = autoResolvedApi.data?.auto_resolved_count ?? 0;

  return (
    <div className="space-y-5 max-w-[1600px] mx-auto">
      {/* Industry-standard Telecom KPIs (CSSR / TCH Drop / MOS / Availability) */}
      <TelecomKPIBar refreshKey={refreshKey} />

      {/* KPI Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
        <KPICard
          icon={<BarChart3 className="h-4 w-4" />}
          label="Total Records"
          value={totalRecords.toLocaleString()}
          sub="Call detail records loaded for analysis"
          accent="from-teal-500/20 to-teal-500/5"
          iconColor="text-teal-400"
          valueColor="text-teal-400"
          trendValue={changes?.total_records_change_pct}
          trendLabel="%"
          sparklineData={sparklines?.records}
          sparklineColor="#14b8a6"
        />
        <KPICard
          icon={<TrendingUp className="h-4 w-4" />}
          label="Analyses Completed"
          value={(stats?.total_analyses || 0).toLocaleString()}
          sub="Each record scanned by 5 AI agents"
          accent="from-blue-500/20 to-blue-500/5"
          iconColor="text-blue-400"
          valueColor="text-blue-400"
          trendValue={changes?.total_records_change_pct}
          trendLabel="%"
          sparklineData={sparklines?.records}
          sparklineColor="#3b82f6"
        />
        <KPICard
          icon={<ShieldAlert className="h-4 w-4" />}
          label="Overall Risk Level"
          value={`${stats?.avg_risk_score || 0} / 100`}
          sub={
            (stats?.avg_risk_score || 0) >= 50
              ? "High — immediate attention needed"
              : (stats?.avg_risk_score || 0) >= 25
              ? "Moderate — review recommended"
              : "Low — system looks healthy"
          }
          accent={
            (stats?.avg_risk_score || 0) >= 50
              ? "from-red-500/20 to-red-500/5"
              : (stats?.avg_risk_score || 0) >= 25
              ? "from-amber-500/20 to-amber-500/5"
              : "from-emerald-500/20 to-emerald-500/5"
          }
          iconColor={
            (stats?.avg_risk_score || 0) >= 50
              ? "text-red-400"
              : (stats?.avg_risk_score || 0) >= 25
              ? "text-amber-400"
              : "text-emerald-400"
          }
          valueColor={
            (stats?.avg_risk_score || 0) >= 50
              ? "text-red-400"
              : (stats?.avg_risk_score || 0) >= 25
              ? "text-amber-400"
              : "text-emerald-400"
          }
          trendValue={changes?.risk_score_change}
          trendLabel="pts"
          invertTrend
          sparklineData={sparklines?.risk}
          sparklineColor={
            (stats?.avg_risk_score || 0) >= 50 ? "#ef4444" :
            (stats?.avg_risk_score || 0) >= 25 ? "#f59e0b" : "#22c55e"
          }
        />
        <KPICard
          icon={<Headphones className="h-4 w-4" />}
          label="Call Quality"
          value={`${stats?.avg_quality_score || 0} / 5`}
          sub={
            (stats?.avg_quality_score || 0) >= 4
              ? `Excellent — ${stats?.drop_rate || 0}% drop rate`
              : (stats?.avg_quality_score || 0) >= 3
              ? `Good — ${stats?.drop_rate || 0}% drop rate`
              : `Needs attention — ${stats?.drop_rate || 0}% drop rate`
          }
          accent="from-violet-500/20 to-violet-500/5"
          iconColor="text-violet-400"
          valueColor="text-violet-400"
          trendValue={changes?.quality_change}
          trendLabel=""
          sparklineData={sparklines?.quality}
          sparklineColor="#8b5cf6"
        />
        <KPICard
          icon={<CheckCircle2 className="h-4 w-4" />}
          label="Auto-Resolved (24h)"
          value={autoResolvedCount.toLocaleString()}
          sub={autoResolvedCount > 0 ? "Issues fixed automatically by AI agents" : "No auto-resolutions yet — run a demo"}
          accent="from-emerald-500/20 to-emerald-500/5"
          iconColor="text-emerald-400"
          valueColor="text-emerald-400"
        />
      </div>

      {/* AI Impact Ledger — shows ₹ value saved by the AI agents */}
      <ImpactLedger refreshKey={refreshKey} />

      {/* Live Automation Feed — shows what AI did automatically */}
      <LiveAutomationFeed />

      {/* Agent Status */}
      <AgentStatusCards refreshKey={refreshKey} />

      {/* Charts + Activity */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="lg:col-span-2">
          <MetricsCharts refreshKey={refreshKey} />
        </div>
        <LiveActivityFeed events={agentEvents} />
      </div>

      {/* Data Ingestion */}
      <div className="max-w-md">
        <CDRUpload batchProgress={batchProgress} streamState={streamState} onDataGenerated={triggerRefresh} />
      </div>
    </div>
  );
}

function KPICard({
  icon,
  label,
  value,
  sub,
  accent,
  iconColor,
  valueColor,
  trendValue,
  trendLabel = "",
  invertTrend = false,
  sparklineData,
  sparklineColor = "#14b8a6",
}: {
  icon: React.ReactNode;
  label: string;
  value: string;
  sub: string;
  accent: string;
  iconColor: string;
  valueColor: string;
  trendValue?: number;
  trendLabel?: string;
  invertTrend?: boolean;
  sparklineData?: number[];
  sparklineColor?: string;
}) {
  const hasTrend = trendValue !== undefined && trendValue !== 0;
  const isPositive = invertTrend ? trendValue! < 0 : trendValue! > 0;
  const TrendIcon = !hasTrend ? Minus : isPositive ? TrendingUp : TrendingDown;
  const trendColor = !hasTrend ? "text-muted-foreground" : isPositive ? "text-emerald-400" : "text-red-400";

  const chartData = sparklineData?.map((v) => ({ v })) || [];

  return (
    <div className={`glass rounded-xl p-4 bg-gradient-to-br ${accent} relative overflow-hidden`}>
      <div className="flex items-center justify-between mb-2">
        <div className="flex items-center gap-2">
          <div className={iconColor}>{icon}</div>
          <p className="text-[11px] text-muted-foreground font-medium">{label}</p>
        </div>
        {chartData.length > 1 && (
          <div className="w-[50px] h-[20px]">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={chartData}>
                <Line
                  type="monotone"
                  dataKey="v"
                  stroke={sparklineColor}
                  strokeWidth={1.5}
                  dot={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>
      <div className="flex items-baseline gap-2">
        <p className={`text-2xl md:text-2xl text-lg font-bold ${valueColor}`}>{value}</p>
        {hasTrend && (
          <span className={`flex items-center gap-0.5 text-[10px] font-semibold ${trendColor}`}>
            <TrendIcon className="h-3 w-3" />
            {Math.abs(trendValue!).toFixed(1)}{trendLabel}
          </span>
        )}
      </div>
      <p className="text-[10px] text-muted-foreground mt-0.5">{sub}</p>
    </div>
  );
}
