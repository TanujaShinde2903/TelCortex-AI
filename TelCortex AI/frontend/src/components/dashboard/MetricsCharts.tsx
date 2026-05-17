"use client";

import { useEffect, useState } from "react";
import {
  AreaChart, Area, BarChart, Bar, LineChart, Line,
  XAxis, YAxis, CartesianGrid,
  Tooltip, ResponsiveContainer, PieChart, Pie, Cell, Legend,
  ReferenceDot,
} from "recharts";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Skeleton } from "@/components/ui/skeleton";
import { BarChart3, TrendingUp, PieChartIcon, Activity, X } from "lucide-react";
import { useApi } from "@/hooks/useApi";
import { useTheme } from "@/contexts/ThemeContext";
import { useRouter } from "next/navigation";

const COLORS = ["#06b6d4", "#f59e0b", "#10b981", "#ef4444", "#8b5cf6"];
const RISK_COLORS = { low: "#22c55e", medium: "#eab308", high: "#f97316", critical: "#ef4444" };

interface NetworkMetric {
  cell_tower_id: string;
  timestamp: string;
  avg_signal_strength: number;
  dropped_call_rate: number;
  avg_latency_ms: number;
  active_connections: number;
  data_throughput_mbps: number;
  call_success_rate: number;
  avg_call_quality: number;
}

interface RiskDist {
  [agent: string]: { low: number; medium: number; high: number; critical: number };
}

interface DashboardMetrics {
  total_records: number;
  total_analyses: number;
  avg_risk_score: number;
  avg_quality_score: number;
  active_alerts: number;
  critical_alerts: number;
  drop_rate: number;
  risk_by_agent: Record<string, number>;
}

interface TrendPoint {
  timestamp: string;
  fraud_detection: number | null;
  network_anomaly: number | null;
  revenue_leakage: number | null;
  qos_monitor: number | null;
  churn_prediction: number | null;
}

interface AnomalyPoint {
  timestamp: string | null;
  severity: string;
  title: string;
  trend_type: string;
}

interface RiskTrendsData {
  trends: TrendPoint[];
  anomalies: AnomalyPoint[];
}

const TREND_COLORS: Record<string, string> = {
  fraud_detection: "#ef4444",
  network_anomaly: "#06b6d4",
  revenue_leakage: "#f59e0b",
  qos_monitor: "#10b981",
  churn_prediction: "#8b5cf6",
};

const AGENT_LABELS: Record<string, string> = {
  fraud_detection: "Fraud Detection",
  network_anomaly: "Network Health",
  revenue_leakage: "Revenue Assurance",
  qos_monitor: "Quality of Service",
  churn_prediction: "Churn Prediction",
};

const AGENT_SHORT: Record<string, string> = {
  fraud_detection: "Fraud",
  network_anomaly: "Network",
  revenue_leakage: "Revenue",
  qos_monitor: "QoS",
  churn_prediction: "Churn",
};

function NetworkTooltip({ active, payload, label }: { active?: boolean; payload?: Array<{ name: string; value: number; color: string; dataKey: string }>; label?: string }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="glass rounded-lg p-3 text-xs border border-border/50 min-w-[160px]">
      <p className="font-medium text-foreground mb-1.5">{label}</p>
      {payload.map((entry, i) => (
        <div key={i} className="flex justify-between gap-4" style={{ color: entry.color }}>
          <span>{entry.name}</span>
          <span className="font-medium">
            {entry.dataKey === "quality"
              ? `${entry.value.toFixed(1)} / 5`
              : entry.dataKey === "successRate"
              ? `${entry.value.toFixed(0)}%`
              : `${entry.value.toFixed(0)} ms`}
          </span>
        </div>
      ))}
    </div>
  );
}

function CustomTooltip({ active, payload, label }: { active?: boolean; payload?: Array<{ name: string; value: number; color: string }>; label?: string }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="glass rounded-lg p-3 text-xs border border-border/50">
      <p className="font-medium text-foreground mb-1">{label}</p>
      {payload.map((entry, i) => (
        <p key={i} style={{ color: entry.color }}>
          {entry.name}: {typeof entry.value === "number" ? entry.value.toFixed(1) : entry.value}
        </p>
      ))}
    </div>
  );
}

function TrendTooltip({ active, payload, label }: { active?: boolean; payload?: Array<{ name: string; value: number; color: string }>; label?: string }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="glass rounded-lg p-3 text-xs border border-border/50 min-w-[180px]">
      <p className="font-medium text-foreground mb-1.5">{label}</p>
      {payload.filter(e => e.value != null).map((entry, i) => (
        <div key={i} className="flex justify-between gap-4" style={{ color: entry.color }}>
          <span>{AGENT_SHORT[entry.name] || entry.name}</span>
          <span className="font-medium">{entry.value.toFixed(1)}</span>
        </div>
      ))}
    </div>
  );
}

interface MetricsChartsProps {
  refreshKey: number;
  timeRangeHours?: number | null;
  onDrillDown?: (filter: { agent?: string; severity?: string }) => void;
}

const AGENT_KEYS_REVERSE: Record<string, string> = {
  Fraud: "fraud_detection",
  Network: "network_anomaly",
  Revenue: "revenue_leakage",
  QoS: "qos_monitor",
  Churn: "churn_prediction",
};

export default function MetricsCharts({ refreshKey, timeRangeHours, onDrillDown }: MetricsChartsProps) {
  const { theme } = useTheme();
  const router = useRouter();
  const networkApi = useApi<NetworkMetric[]>();
  const riskApi = useApi<RiskDist>();
  const dashApi = useApi<DashboardMetrics>();
  const trendApi = useApi<RiskTrendsData>();
  const [tab, setTab] = useState("network");

  const hoursParam = timeRangeHours ?? 24;

  useEffect(() => {
    const hq = timeRangeHours ? `?hours=${timeRangeHours}` : "";
    networkApi.execute(`/api/metrics/network?limit=60${hq ? `&hours=${timeRangeHours}` : ""}`);
    riskApi.execute("/api/agents/risk-distribution");
    dashApi.execute("/api/metrics/dashboard");
    trendApi.execute(`/api/metrics/risk-trends?hours=${hoursParam}`);
  }, [refreshKey, timeRangeHours]); // eslint-disable-line react-hooks/exhaustive-deps

  const networkData = (networkApi.data || []).map((m) => ({
    time: new Date(m.timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
    quality: m.avg_call_quality,
    latency: m.avg_latency_ms,
    successRate: m.call_success_rate * 100,
  }));

  const riskPieData = dashApi.data?.risk_by_agent
    ? Object.entries(dashApi.data.risk_by_agent).map(([key, val]) => ({
        name: AGENT_SHORT[key] || key,
        value: val,
      }))
    : [];

  const riskBarData = riskApi.data
    ? Object.entries(riskApi.data).map(([key, val]) => ({
        agent: AGENT_SHORT[key] || key,
        ...val,
      }))
    : [];

  const trendData = (trendApi.data?.trends || []).map((t) => ({
    time: new Date(t.timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
    fraud_detection: t.fraud_detection,
    network_anomaly: t.network_anomaly,
    revenue_leakage: t.revenue_leakage,
    qos_monitor: t.qos_monitor,
    churn_prediction: t.churn_prediction,
  }));

  const anomalyMarkers = (trendApi.data?.anomalies || [])
    .filter((a) => a.timestamp)
    .map((a) => ({
      time: new Date(a.timestamp!).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
      severity: a.severity,
      title: a.title,
      trend_type: a.trend_type,
    }));

  const [drillFilter, setDrillFilter] = useState<string | null>(null);

  const gridColor = theme === "dark" ? "hsl(217, 33%, 17%)" : "hsl(220, 13%, 88%)";
  const textColor = theme === "dark" ? "hsl(215, 20%, 55%)" : "hsl(220, 9%, 50%)";
  const textStrong = theme === "dark" ? "hsl(215, 20%, 65%)" : "hsl(220, 9%, 36%)";
  const labelLine = theme === "dark" ? "hsl(215, 20%, 35%)" : "hsl(220, 13%, 75%)";

  const handleBarClick = (data: Record<string, unknown>, severity: string) => {
    const agent = AGENT_KEYS_REVERSE[data.agent as string] || "";
    if (onDrillDown) {
      onDrillDown({ agent, severity });
    } else {
      router.push(`/alerts?agent=${agent}&severity=${severity}`);
    }
    setDrillFilter(`${data.agent} — ${severity}`);
  };

  const handlePieClick = (_: unknown, index: number) => {
    const entry = riskPieData[index];
    if (!entry) return;
    const agentKey = AGENT_KEYS_REVERSE[entry.name] || "";
    router.push(`/alerts?agent=${agentKey}`);
    setDrillFilter(entry.name);
  };

  const isLoading = networkApi.loading && !networkApi.data;
  const [chartHeight, setChartHeight] = useState(260);

  useEffect(() => {
    const updateHeight = () => setChartHeight(window.innerWidth < 768 ? 200 : 260);
    updateHeight();
    window.addEventListener("resize", updateHeight);
    return () => window.removeEventListener("resize", updateHeight);
  }, []);

  const isMobile = chartHeight < 260;

  if (isLoading) {
    return (
      <Card className="glass">
        <CardHeader><Skeleton className="h-5 w-40" /></CardHeader>
        <CardContent><Skeleton className="h-64 w-full" /></CardContent>
      </Card>
    );
  }

  function qualityLabel(score: number) {
    if (score >= 4) return { text: "Excellent", color: "text-emerald-400" };
    if (score >= 3) return { text: "Good", color: "text-green-400" };
    if (score >= 2) return { text: "Fair", color: "text-yellow-400" };
    return { text: "Poor", color: "text-red-400" };
  }

  const avgQuality = dashApi.data?.avg_quality_score || 0;
  const ql = qualityLabel(avgQuality);

  return (
    <Card className="glass">
      <CardHeader className="pb-2">
        <div className="flex items-center justify-between">
          <CardTitle className="text-sm font-medium flex items-center gap-2">
            <BarChart3 className="h-4 w-4 text-teal-400" />
            Analytics
          </CardTitle>
          {dashApi.data && (
            <div className="flex gap-4 text-xs text-muted-foreground">
              <span>
                Call Quality: <strong className={ql.color}>{avgQuality}/5 ({ql.text})</strong>
              </span>
              <span>
                Drop Rate: <strong className={dashApi.data.drop_rate > 5 ? "text-red-400" : "text-foreground"}>
                  {dashApi.data.drop_rate}%
                </strong>
              </span>
            </div>
          )}
        </div>
      </CardHeader>
      <CardContent>
        <Tabs value={tab} onValueChange={setTab}>
          <TabsList className="mb-4 overflow-x-auto flex-nowrap">
            <TabsTrigger value="network" className="text-xs gap-1">
              <TrendingUp className="h-3 w-3" /> Network Health
            </TabsTrigger>
            <TabsTrigger value="risk" className="text-xs gap-1">
              <BarChart3 className="h-3 w-3" /> Risk Breakdown
            </TabsTrigger>
            <TabsTrigger value="distribution" className="text-xs gap-1">
              <PieChartIcon className="h-3 w-3" /> Agent Comparison
            </TabsTrigger>
            <TabsTrigger value="trends" className="text-xs gap-1">
              <Activity className="h-3 w-3" /> Risk Trends
            </TabsTrigger>
          </TabsList>

          <TabsContent value="network">
            {networkData.length === 0 ? (
              <div className="flex items-center justify-center h-64 text-muted-foreground text-sm">
                No network metrics available yet
              </div>
            ) : (
              <div>
                <div className="flex items-center justify-center gap-6 mb-3 text-[11px]">
                  <span className="flex items-center gap-1.5">
                    <span className="w-3 h-[3px] rounded bg-cyan-400 inline-block" />
                    Call Quality (0–5)
                  </span>
                  <span className="flex items-center gap-1.5">
                    <span className="w-3 h-[3px] rounded bg-amber-400 inline-block" />
                    Latency (ms)
                  </span>
                  <span className="flex items-center gap-1.5">
                    <span className="w-3 h-[3px] rounded bg-emerald-400 inline-block" />
                    Success Rate (%)
                  </span>
                </div>
                <ResponsiveContainer width="100%" height={chartHeight}>
                  <AreaChart data={networkData}>
                    <defs>
                      <linearGradient id="qualityGrad" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#06b6d4" stopOpacity={0.3} />
                        <stop offset="95%" stopColor="#06b6d4" stopOpacity={0} />
                      </linearGradient>
                      <linearGradient id="latencyGrad" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#f59e0b" stopOpacity={0.15} />
                        <stop offset="95%" stopColor="#f59e0b" stopOpacity={0} />
                      </linearGradient>
                      <linearGradient id="successGrad" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#10b981" stopOpacity={0.15} />
                        <stop offset="95%" stopColor="#10b981" stopOpacity={0} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke={gridColor} />
                    <XAxis dataKey="time" tick={{ fontSize: 10, fill: textColor }} />
                    {!isMobile && (
                      <YAxis
                        yAxisId="quality"
                        orientation="left"
                        domain={[0, 5]}
                        tick={{ fontSize: 10, fill: "#06b6d4" }}
                        label={{ value: "Quality", angle: -90, position: "insideLeft", style: { fontSize: 10, fill: "#06b6d4" } }}
                      />
                    )}
                    {isMobile && <YAxis yAxisId="quality" hide domain={[0, 5]} />}
                    {!isMobile && (
                      <YAxis
                        yAxisId="latency"
                        orientation="right"
                        tick={{ fontSize: 10, fill: "#f59e0b" }}
                        label={{ value: "Latency (ms)", angle: 90, position: "insideRight", style: { fontSize: 10, fill: "#f59e0b" } }}
                      />
                    )}
                    {isMobile && <YAxis yAxisId="latency" hide />}
                    <Tooltip content={<NetworkTooltip />} />
                    <Area yAxisId="quality" type="monotone" dataKey="quality" stroke="#06b6d4" fill="url(#qualityGrad)" strokeWidth={2} name="Call Quality" />
                    <Area yAxisId="latency" type="monotone" dataKey="latency" stroke="#f59e0b" fill="url(#latencyGrad)" strokeWidth={1.5} strokeDasharray="4 2" name="Latency" />
                    <Area yAxisId="latency" type="monotone" dataKey="successRate" stroke="#10b981" fill="url(#successGrad)" strokeWidth={1.5} name="Success Rate" />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            )}
          </TabsContent>

          <TabsContent value="risk">
            {riskBarData.length === 0 ? (
              <div className="flex items-center justify-center h-64 text-muted-foreground text-sm">
                No risk data available yet
              </div>
            ) : (
              <div>
                <p className="text-[11px] text-muted-foreground text-center mb-3">
                  How many records each agent flagged, grouped by risk severity
                </p>
                {drillFilter && (
                  <div className="flex items-center gap-2 mb-2">
                    <span className="text-[10px] text-muted-foreground bg-muted/40 px-2 py-0.5 rounded-full">
                      Filtered: {drillFilter}
                    </span>
                    <button onClick={() => setDrillFilter(null)} className="text-muted-foreground hover:text-foreground">
                      <X className="h-3 w-3" />
                    </button>
                  </div>
                )}
                <ResponsiveContainer width="100%" height={chartHeight}>
                  <BarChart data={riskBarData} className="cursor-pointer">
                    <CartesianGrid strokeDasharray="3 3" stroke={gridColor} />
                    <XAxis dataKey="agent" tick={{ fontSize: 11, fill: textStrong }} />
                    <YAxis tick={{ fontSize: 10, fill: textColor }} />
                    <Tooltip content={<CustomTooltip />} />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Bar dataKey="low" stackId="a" fill={RISK_COLORS.low} name="Low Risk" onClick={(data) => handleBarClick(data, "low")} className="cursor-pointer" />
                    <Bar dataKey="medium" stackId="a" fill={RISK_COLORS.medium} name="Medium Risk" onClick={(data) => handleBarClick(data, "medium")} className="cursor-pointer" />
                    <Bar dataKey="high" stackId="a" fill={RISK_COLORS.high} name="High Risk" onClick={(data) => handleBarClick(data, "high")} className="cursor-pointer" />
                    <Bar dataKey="critical" stackId="a" fill={RISK_COLORS.critical} name="Critical" radius={[4, 4, 0, 0]} onClick={(data) => handleBarClick(data, "critical")} className="cursor-pointer" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </TabsContent>

          <TabsContent value="distribution">
            {riskPieData.length === 0 ? (
              <div className="flex items-center justify-center h-64 text-muted-foreground text-sm">
                No distribution data available yet
              </div>
            ) : (
              <div>
                <p className="text-[11px] text-muted-foreground text-center mb-3">
                  Average risk score per agent — higher means more issues detected
                </p>
                <ResponsiveContainer width="100%" height={chartHeight}>
                  <PieChart>
                    <Pie
                      data={riskPieData}
                      cx="50%"
                      cy="50%"
                      innerRadius={60}
                      outerRadius={100}
                      paddingAngle={4}
                      dataKey="value"
                      label={({ name, value }) => `${name}: ${value}`}
                      labelLine={{ stroke: labelLine }}
                      onClick={handlePieClick}
                      className="cursor-pointer"
                    >
                      {riskPieData.map((_, index) => (
                        <Cell key={index} fill={COLORS[index % COLORS.length]} className="cursor-pointer" />
                      ))}
                    </Pie>
                    <Tooltip content={<CustomTooltip />} />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                  </PieChart>
                </ResponsiveContainer>
              </div>
            )}
          </TabsContent>

          <TabsContent value="trends">
            {trendData.length === 0 ? (
              <div className="flex items-center justify-center h-64 text-muted-foreground text-sm">
                No trend data available yet — process a batch to see risk trends over time
              </div>
            ) : (
              <div>
                <div className="flex items-center justify-center gap-4 mb-3 text-[11px] flex-wrap">
                  {Object.entries(TREND_COLORS).map(([key, color]) => (
                    <span key={key} className="flex items-center gap-1.5">
                      <span className="w-3 h-[3px] rounded inline-block" style={{ backgroundColor: color }} />
                      {AGENT_SHORT[key] || key}
                    </span>
                  ))}
                  {anomalyMarkers.length > 0 && (
                    <span className="flex items-center gap-1.5">
                      <span className="w-2.5 h-2.5 rounded-full bg-red-500 inline-block" />
                      Anomaly
                    </span>
                  )}
                </div>
                <ResponsiveContainer width="100%" height={chartHeight}>
                  <LineChart data={trendData}>
                    <CartesianGrid strokeDasharray="3 3" stroke={gridColor} />
                    <XAxis dataKey="time" tick={{ fontSize: 10, fill: textColor }} />
                    <YAxis domain={[0, 100]} tick={{ fontSize: 10, fill: textColor }} label={{ value: "Risk Score", angle: -90, position: "insideLeft", style: { fontSize: 10, fill: textColor } }} />
                    <Tooltip content={<TrendTooltip />} />
                    {Object.entries(TREND_COLORS).map(([key, color]) => (
                      <Line
                        key={key}
                        type="monotone"
                        dataKey={key}
                        stroke={color}
                        strokeWidth={1.5}
                        dot={false}
                        connectNulls
                        name={key}
                      />
                    ))}
                    {anomalyMarkers.map((marker, idx) => {
                      const matchIdx = trendData.findIndex((d) => d.time === marker.time);
                      if (matchIdx < 0) return null;
                      return (
                        <ReferenceDot
                          key={`anomaly-${idx}`}
                          x={marker.time}
                          y={50}
                          r={5}
                          fill={marker.severity === "critical" ? "#ef4444" : "#f59e0b"}
                          stroke="#fff"
                          strokeWidth={1.5}
                        />
                      );
                    })}
                  </LineChart>
                </ResponsiveContainer>
                {anomalyMarkers.length > 0 && (
                  <div className="mt-3 space-y-1">
                    <p className="text-[11px] text-muted-foreground font-medium">Detected Anomalies:</p>
                    {anomalyMarkers.slice(0, 5).map((a, i) => (
                      <div key={i} className="flex items-center gap-2 text-[10px]">
                        <span className={`w-1.5 h-1.5 rounded-full ${a.severity === "critical" ? "bg-red-500" : "bg-amber-500"}`} />
                        <span className="text-muted-foreground">{a.time}</span>
                        <span className="text-foreground truncate">{a.title}</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </TabsContent>
        </Tabs>
      </CardContent>
    </Card>
  );
}
