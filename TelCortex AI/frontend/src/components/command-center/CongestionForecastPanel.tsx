"use client";

import React, { useState, useCallback } from "react";
import {
  Radio, TrendingUp, TrendingDown, Minus, Activity,
  RefreshCw, Loader2, AlertTriangle, Zap, Timer, BrainCircuit,
} from "lucide-react";
import {
  AreaChart, Area, XAxis, YAxis, Tooltip, ResponsiveContainer, ReferenceLine,
} from "recharts";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { useApi } from "@/hooks/useApi";
import { useOperatorContext } from "@/contexts/OperatorContext";
import { apiFetch } from "@/lib/utils";
import type {
  TowerForecast,
  FleetCongestionSummary,
  CongestionTier,
  CongestionDriver,
  ForecastPoint,
} from "@/lib/congestion-types";
import { TIER_BG, TIER_BAR_COLOR, probToTier } from "@/lib/congestion-types";

// �"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?
// Sub-components
// �"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?

function TierBadge({ tier }: { tier: CongestionTier }) {
  return (
    <span className={`text-[10px] px-2 py-0.5 rounded-full border font-semibold uppercase tracking-wide ${TIER_BG[tier]}`}>
      {tier}
    </span>
  );
}

function UtilBar({ value, tier }: { value: number; tier: CongestionTier }) {
  return (
    <div className="flex items-center gap-2">
      <div className="flex-1 h-1.5 rounded-full bg-white/10 overflow-hidden">
        <div
          className={`h-full rounded-full transition-all ${TIER_BAR_COLOR[tier]}`}
          style={{ width: `${Math.min(100, value)}%` }}
        />
      </div>
      <span className="text-xs tabular-nums w-10 text-right font-mono">{value.toFixed(1)}%</span>
    </div>
  );
}

function DriverRow({ driver }: { driver: CongestionDriver }) {
  const positive = driver.direction === "increases_congestion";
  const Icon = positive ? TrendingUp : (driver.shap_impact === 0 ? Minus : TrendingDown);
  const color = positive ? "text-red-400" : "text-emerald-400";
  const barWidth = Math.min(100, Math.abs(driver.shap_impact) * 300);
  return (
    <div className="flex items-center gap-2 text-xs">
      <Icon className={`h-3 w-3 flex-shrink-0 ${color}`} />
      <span className="w-36 truncate text-foreground/80">{driver.feature}</span>
      <span className="w-14 text-right tabular-nums text-muted-foreground">
        {driver.value.toFixed(2)}
      </span>
      <div className="flex-1 h-1 rounded bg-white/5 overflow-hidden">
        <div
          className={`h-full rounded ${positive ? "bg-red-400/60" : "bg-emerald-400/60"}`}
          style={{ width: `${barWidth}%` }}
        />
      </div>
      <span className={`w-14 text-right tabular-nums ${color}`}>
        {driver.shap_impact >= 0 ? "+" : ""}{driver.shap_impact.toFixed(3)}
      </span>
    </div>
  );
}

// �"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?
// Custom Recharts tooltip
// �"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?

function ForecastTooltip({ active, payload, label }: any) {
  if (!active || !payload?.length) return null;
  const pt = payload[0]?.payload as ForecastPoint;
  if (!pt) return null;
  const time = new Date(pt.ts).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  return (
    <div className="bg-card/95 border border-border/50 rounded-lg px-3 py-2 text-xs shadow-lg">
      <p className="text-muted-foreground mb-1">{time}</p>
      <p className="text-foreground font-semibold">
        Util: <span className="font-mono">{pt.predicted_utilization.toFixed(1)}%</span>
      </p>
      <p className="text-muted-foreground">
        Cong. prob: <span className="font-mono text-orange-400">
          {(pt.congestion_probability * 100).toFixed(0)}%
        </span>
      </p>
      <p className="text-muted-foreground">
        Range: <span className="font-mono">{pt.yhat_lower}�?"{pt.yhat_upper}%</span>
      </p>
    </div>
  );
}

// �"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?
// Expanded tower detail with forecast chart + drivers
// �"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?

function TowerDetail({
  towerId,
  operatorId,
}: {
  towerId: string;
  operatorId: string;
}) {
  const { data, loading, error, execute } = useApi<{ status: string; data: TowerForecast }>();

  React.useEffect(() => {
    execute(`/api/congestion/towers/${towerId}?operator_id=${operatorId}&horizon_hours=4`);
  }, [towerId, operatorId]); // eslint-disable-line

  const forecast = data?.data;

  if (loading) return (
    <div className="space-y-2 px-4 pb-3">
      {[...Array(3)].map((_, i) => <Skeleton key={i} className="h-6 rounded" />)}
    </div>
  );

  if (error || !forecast) return (
    <p className="text-xs text-muted-foreground px-4 pb-3">Failed to load tower detail.</p>
  );

  const chartData = forecast.forecast_series.slice(0, 24);  // max 24 points

  return (
    <div className="px-4 pb-3 pt-1 space-y-3 border-t border-white/5">
      {/* Forecast chart */}
      {chartData.length > 0 && (
        <div>
          <p className="text-[10px] text-muted-foreground mb-1.5">
            Utilization forecast (next {forecast.horizon_minutes / 60}h)
          </p>
          <ResponsiveContainer width="100%" height={110}>
            <AreaChart data={chartData} margin={{ top: 4, right: 4, left: -24, bottom: 0 }}>
              <defs>
                <linearGradient id="utilGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#f97316" stopOpacity={0.3} />
                  <stop offset="95%" stopColor="#f97316" stopOpacity={0.0} />
                </linearGradient>
              </defs>
              <XAxis
                dataKey="ts"
                tickFormatter={(v) => new Date(v).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                tick={{ fontSize: 9, fill: "rgba(255,255,255,0.35)" }}
                axisLine={false} tickLine={false}
                interval="preserveStartEnd"
              />
              <YAxis
                domain={[0, 100]}
                tick={{ fontSize: 9, fill: "rgba(255,255,255,0.35)" }}
                axisLine={false} tickLine={false}
              />
              <Tooltip content={<ForecastTooltip />} />
              <ReferenceLine y={80} stroke="rgba(239,68,68,0.4)" strokeDasharray="3 3"
                label={{ value: "80%", position: "insideTopRight", fontSize: 8,
                  fill: "rgba(239,68,68,0.6)" }} />
              <Area
                type="monotone" dataKey="predicted_utilization"
                stroke="#f97316" strokeWidth={1.5}
                fill="url(#utilGrad)"
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      )}

      {/* Live telemetry row */}
      <div className="grid grid-cols-3 gap-2 text-xs">
        {[
          { label: "Active users", value: forecast.current_active_users.toLocaleString() },
          { label: "Throughput", value: `${forecast.current_throughput_mbps.toFixed(1)} Mbps` },
          { label: "Latency", value: `${forecast.current_latency_ms.toFixed(0)} ms` },
        ].map((item) => (
          <div key={item.label} className="rounded-lg bg-white/5 border border-white/10 p-2 text-center">
            <p className="text-[10px] text-muted-foreground">{item.label}</p>
            <p className="font-semibold font-mono text-foreground">{item.value}</p>
          </div>
        ))}
      </div>

      {/* Top drivers */}
      {forecast.top_drivers.length > 0 && (
        <div>
          <div className="flex items-center gap-2 text-[10px] text-muted-foreground border-b border-white/5 pb-1 mb-1">
            <span className="w-3" />
            <span className="w-36">Feature</span>
            <span className="w-14 text-right">Value</span>
            <span className="flex-1">Impact</span>
            <span className="w-14 text-right">SHAP</span>
          </div>
          {forecast.top_drivers.slice(0, 8).map((d, i) => (
            <DriverRow key={i} driver={d} />
          ))}
        </div>
      )}

      <p className="text-[10px] text-muted-foreground/60 italic">
        Model: {forecast.model_type} · v{forecast.model_version?.split(":")[0]} ·
        confidence {(forecast.confidence_score * 100).toFixed(0)}%
      </p>
    </div>
  );
}

// �"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?
// Tower row in the list
// �"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?

function TowerRow({
  tower,
  operatorId,
}: {
  tower: FleetCongestionSummary["top_congested"][number];
  operatorId: string;
}) {
  const [expanded, setExpanded] = useState(false);
  const tier = tower.congestion_tier;

  return (
    <div className="border-b border-white/5 last:border-0">
      <div
        className="flex items-center gap-3 px-4 py-2.5 hover:bg-white/5 transition-colors cursor-pointer"
        onClick={() => setExpanded((v) => !v)}
      >
        <Radio className={`h-3.5 w-3.5 flex-shrink-0 ${
          tier === "critical" ? "text-red-400 animate-pulse" :
          tier === "high" ? "text-orange-400" :
          tier === "medium" ? "text-yellow-400" : "text-emerald-400"
        }`} />
        <span className="text-xs font-mono flex-1 truncate">{tower.tower_id}</span>
        <UtilBar value={tower.predicted_utilization} tier={tier} />
        <TierBadge tier={tier} />
        <span className="text-[10px] text-muted-foreground w-8 text-right tabular-nums">
          {(tower.congestion_probability * 100).toFixed(0)}%
        </span>
      </div>
      {expanded && (
        <TowerDetail towerId={tower.tower_id} operatorId={operatorId} />
      )}
    </div>
  );
}

// �"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?
// Fleet stat chip
// �"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?

function StatChip({ label, value, color }: { label: string; value: string; color: string }) {
  return (
    <div className="flex flex-col items-center gap-0.5 px-3 py-2 rounded-xl bg-white/5 border border-white/10 min-w-[72px]">
      <span className={`text-sm font-bold tabular-nums ${color}`}>{value}</span>
      <span className="text-[10px] text-muted-foreground">{label}</span>
    </div>
  );
}

// �"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?
// Main panel
// �"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?

interface CongestionForecastPanelProps {
  refreshKey?: number;
}

export default function CongestionForecastPanel({ refreshKey }: CongestionForecastPanelProps) {
  const { operatorId } = useOperatorContext();
  const [retraining, setRetraining] = useState(false);
  const [retrainMsg, setRetrainMsg] = useState<string | null>(null);

  const { data: fleetData, loading: fleetLoading, error: fleetError, execute: fleetExec } =
    useApi<{ status: string; data: FleetCongestionSummary }>();

  const load = useCallback(() => {
    fleetExec(`/api/congestion/fleet?operator_id=${operatorId}`);
  }, [operatorId, fleetExec]);

  // Initial load + refresh key
  React.useEffect(() => { load(); }, [refreshKey]); // eslint-disable-line

  const fleet = fleetData?.data;

  const handleRetrain = async () => {
    setRetraining(true);
    setRetrainMsg(null);
    try {
      const res = await apiFetch<{ status: string; message: string }>(
        `/api/congestion/retrain`,
        { method: "POST", body: JSON.stringify({ operator_id: operatorId }) },
      );
      setRetrainMsg(res.message ?? "Retrain started");
      setTimeout(() => { load(); setRetrainMsg(null); }, 12000);
    } catch (e: unknown) {
      setRetrainMsg((e as Error).message ?? "Retrain failed");
    } finally {
      setRetraining(false);
    }
  };

  const topCongested = fleet?.top_congested ?? [];
  const tiers = fleet?.tiers ?? { critical: 0, high: 0, medium: 0, low: 0 };

  return (
    <Card className="glass border-white/10">
      <CardHeader className="pb-3">
        <div className="flex items-center justify-between gap-3 flex-wrap">
          <CardTitle className="text-sm flex items-center gap-2">
            <Activity className="h-4 w-4 text-orange-400" />
            Tower Congestion Forecast
            {fleet && (
              <Badge className="ml-1 bg-orange-500/20 text-orange-400 border-orange-500/30 text-xs">
                {fleet.total_towers} towers
              </Badge>
            )}
          </CardTitle>

          <div className="flex items-center gap-2">
            <button
              onClick={load}
              className="p-1.5 rounded-lg hover:bg-white/10 transition-colors"
              title="Refresh fleet summary"
            >
              <RefreshCw className={`h-3.5 w-3.5 text-muted-foreground ${fleetLoading ? "animate-spin" : ""}`} />
            </button>
            <button
              onClick={handleRetrain}
              disabled={retraining}
              className="flex items-center gap-1.5 px-3 py-1.5 text-xs rounded-lg
                         bg-orange-500/20 text-orange-400 border border-orange-500/30
                         hover:bg-orange-500/30 transition-colors disabled:opacity-50"
              title="Retrain models (admin)"
            >
              {retraining ? <Loader2 className="h-3 w-3 animate-spin" /> : <Zap className="h-3 w-3" />}
              {retraining ? "Training�?�" : "Retrain"}
            </button>
          </div>
        </div>

        {retrainMsg && (
          <p className="text-xs text-orange-400 mt-1">{retrainMsg}</p>
        )}
      </CardHeader>

      <CardContent className="space-y-4">
        {/* Fleet KPI chips */}
        {fleetLoading && !fleet ? (
          <div className="flex gap-2 flex-wrap">
            {[...Array(4)].map((_, i) => <Skeleton key={i} className="h-14 w-20 rounded-xl" />)}
          </div>
        ) : fleet ? (
          <>
            <div className="flex gap-2 flex-wrap">
              <StatChip
                label="Avg util"
                value={`${fleet.fleet_avg_utilization.toFixed(1)}%`}
                color={fleet.fleet_avg_utilization >= 80 ? "text-red-400" :
                       fleet.fleet_avg_utilization >= 65 ? "text-orange-400" : "text-emerald-400"}
              />
              <StatChip
                label="Avg cong."
                value={`${(fleet.fleet_avg_congestion_prob * 100).toFixed(0)}%`}
                color={probToTier(fleet.fleet_avg_congestion_prob) === "critical" ? "text-red-400" :
                       probToTier(fleet.fleet_avg_congestion_prob) === "high" ? "text-orange-400" : "text-emerald-400"}
              />
              {(["critical", "high"] as CongestionTier[]).map((t) => (
                <StatChip
                  key={t}
                  label={t}
                  value={String(tiers[t] ?? 0)}
                  color={t === "critical" ? "text-red-400" : "text-orange-400"}
                />
              ))}
            </div>

            {/* Top congested towers list */}
            {topCongested.length > 0 ? (
              <div className="rounded-xl border border-white/10 overflow-hidden">
                {/* Header */}
                <div className="grid grid-cols-[auto_1fr_160px_80px_50px] gap-3 items-center px-4 py-2 text-[10px] text-muted-foreground border-b border-white/5 bg-white/3">
                  <span className="w-3.5" />
                  <span>Tower</span>
                  <span>Utilization</span>
                  <span>Tier</span>
                  <span className="text-right">Cong. %</span>
                </div>
                <div className="divide-y divide-white/5">
                  {topCongested.map((t) => (
                    <TowerRow key={t.tower_id} tower={t} operatorId={operatorId} />
                  ))}
                </div>
              </div>
            ) : (
              <div className="flex flex-col items-center justify-center py-8 text-muted-foreground gap-2">
                <Activity className="h-8 w-8 opacity-30" />
                <p className="text-sm">No congestion forecasts available</p>
                <p className="text-xs opacity-60">Click Retrain to train the forecasting models</p>
              </div>
            )}
          </>
        ) : (
          <div className="flex flex-col items-center justify-center py-8 gap-3 text-center">
            <BrainCircuit className="h-8 w-8 text-muted-foreground opacity-30" />
            <div>
              <p className="text-sm text-muted-foreground">No congestion model trained yet</p>
              <p className="text-xs text-muted-foreground opacity-70 mt-1">
                Click <span className="text-orange-400">Retrain</span> to train XGBoost + Prophet models
              </p>
            </div>
          </div>
        )}

        {fleetError && (
          <div className="flex items-center gap-2 text-xs text-red-400">
            <AlertTriangle className="h-3.5 w-3.5" />
            {fleetError}
          </div>
        )}

        <div className="flex items-center gap-1.5 pt-1 border-t border-white/5">
          <Timer className="h-3 w-3 text-muted-foreground" />
          <p className="text-[10px] text-muted-foreground">
            4-hour ensemble forecast · XGBoost (global) + Prophet (per-tower) ·
            click any tower to expand full forecast chart and SHAP drivers
          </p>
        </div>
      </CardContent>
    </Card>
  );
}
