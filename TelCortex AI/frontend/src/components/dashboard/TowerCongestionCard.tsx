"use client";

/**
 * TowerCongestionCard �?" Compact per-tower ML congestion forecast badge.
 *
 * Designed to be embedded inside the existing TowerHealthCard or
 * placed in the Towers page tower grid for at-a-glance congestion
 * status derived from the forecasting ML models.
 *
 * Usage:
 *   <TowerCongestionCard towerId="TWR-001" operatorId="default" />
 *
 * Shows:
 *  - Congestion tier badge (critical / high / medium / low)
 *  - Predicted utilization bar
 *  - Congestion probability %
 *  - Forecast horizon
 *  - Mini 8-point sparkline of the forecast series
 *  - Top 3 SHAP drivers on hover/expand
 */

import React, { useEffect, useState } from "react";
import { Radio, TrendingUp, TrendingDown, Timer, Loader2, AlertCircle } from "lucide-react";
import {
  LineChart, Line, ResponsiveContainer, Tooltip as RTooltip, ReferenceLine,
} from "recharts";
import { useApi } from "@/hooks/useApi";
import type { TowerForecast, CongestionTier, CongestionDriver } from "@/lib/congestion-types";
import { TIER_BG, TIER_BAR_COLOR, TIER_COLOR } from "@/lib/congestion-types";

// �"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?
// Helpers
// �"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?

function MiniSparkline({ data }: { data: Array<{ v: number }> }) {
  if (!data.length) return null;
  return (
    <ResponsiveContainer width="100%" height={28}>
      <LineChart data={data} margin={{ top: 2, right: 2, left: 2, bottom: 2 }}>
        <ReferenceLine y={80} stroke="rgba(239,68,68,0.35)" strokeDasharray="2 2" />
        <Line
          type="monotone"
          dataKey="v"
          stroke="#f97316"
          strokeWidth={1.5}
          dot={false}
          isAnimationActive={false}
        />
        <RTooltip
          content={({ payload }) => {
            const val = payload?.[0]?.value as number | undefined;
            return val !== undefined ? (
              <div className="bg-card border border-border/50 rounded px-2 py-1 text-[10px] font-mono">
                {val.toFixed(1)}%
              </div>
            ) : null;
          }}
        />
      </LineChart>
    </ResponsiveContainer>
  );
}

function UtilBar({ value, tier }: { value: number; tier: CongestionTier }) {
  return (
    <div className="flex items-center gap-2">
      <div className="flex-1 h-1 rounded-full bg-white/10 overflow-hidden">
        <div
          className={`h-full rounded-full ${TIER_BAR_COLOR[tier]}`}
          style={{ width: `${Math.min(100, value)}%` }}
        />
      </div>
      <span className={`text-xs tabular-nums font-mono ${TIER_COLOR[tier]}`}>
        {value.toFixed(1)}%
      </span>
    </div>
  );
}

function DriverChip({ d }: { d: CongestionDriver }) {
  const positive = d.direction === "increases_congestion";
  return (
    <div className="flex items-center gap-1 text-[10px]">
      {positive
        ? <TrendingUp className="h-2.5 w-2.5 text-red-400 flex-shrink-0" />
        : <TrendingDown className="h-2.5 w-2.5 text-emerald-400 flex-shrink-0" />}
      <span className="text-muted-foreground truncate">{d.feature}</span>
      <span className={`ml-auto font-mono tabular-nums ${positive ? "text-red-400" : "text-emerald-400"}`}>
        {d.shap_impact >= 0 ? "+" : ""}{d.shap_impact.toFixed(3)}
      </span>
    </div>
  );
}

// �"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?
// Main component
// �"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?

interface TowerCongestionCardProps {
  towerId: string;
  operatorId?: string;
  horizonHours?: number;
  compact?: boolean;
}

export default function TowerCongestionCard({
  towerId,
  operatorId = "default",
  horizonHours = 4,
  compact = false,
}: TowerCongestionCardProps) {
  const [expanded, setExpanded] = useState(false);
  const { data, loading, error, execute } = useApi<{ status: string; data: TowerForecast }>();

  useEffect(() => {
    execute(
      `/api/congestion/towers/${towerId}?operator_id=${operatorId}&horizon_hours=${horizonHours}`,
    );
  }, [towerId, operatorId, horizonHours]); // eslint-disable-line

  if (loading) {
    return (
      <div className="flex items-center gap-2 text-xs text-muted-foreground p-3">
        <Loader2 className="h-3.5 w-3.5 animate-spin" />
        <span>Loading forecast�?�</span>
      </div>
    );
  }

  if (error || !data?.data) {
    return (
      <div className="flex items-center gap-2 text-xs text-red-400/60 p-3">
        <AlertCircle className="h-3.5 w-3.5" />
        <span>Forecast unavailable</span>
      </div>
    );
  }

  const f = data.data;
  const tier = f.congestion_tier;
  const sparkData = f.forecast_series
    .slice(0, 8)
    .map((p) => ({ v: p.predicted_utilization }));

  return (
    <div
      className="rounded-xl border border-white/10 bg-card/40 backdrop-blur-sm overflow-hidden"
      onClick={() => !compact && setExpanded((v) => !v)}
      style={{ cursor: compact ? "default" : "pointer" }}
    >
      {/* Header row */}
      <div className="flex items-center gap-2 px-3 py-2">
        <Radio className={`h-3.5 w-3.5 flex-shrink-0 ${
          tier === "critical" ? "text-red-400 animate-pulse" : TIER_COLOR[tier]
        }`} />
        <span className="text-xs font-semibold flex-1">{towerId}</span>
        <span className={`text-[10px] px-2 py-0.5 rounded-full border font-semibold uppercase tracking-wide ${TIER_BG[tier]}`}>
          {tier}
        </span>
        <span className={`text-xs font-mono tabular-nums ${TIER_COLOR[tier]}`}>
          {(f.congestion_probability * 100).toFixed(0)}%
        </span>
        <Timer className="h-3 w-3 text-muted-foreground" />
        <span className="text-[10px] text-muted-foreground">{horizonHours}h</span>
      </div>

      {/* Utilization bar */}
      <div className="px-3 pb-2">
        <UtilBar value={f.predicted_utilization} tier={tier} />
      </div>

      {/* Mini sparkline */}
      {sparkData.length > 0 && (
        <div className="px-2 pb-1">
          <MiniSparkline data={sparkData} />
        </div>
      )}

      {/* Expanded detail */}
      {!compact && expanded && (
        <div className="px-3 pb-3 pt-1 border-t border-white/5 space-y-2.5">
          {/* Current telemetry */}
          <div className="grid grid-cols-2 gap-1.5 text-[10px]">
            {[
              ["Users", f.current_active_users.toLocaleString()],
              ["Throughput", `${f.current_throughput_mbps.toFixed(1)} Mbps`],
              ["Latency", `${f.current_latency_ms.toFixed(0)} ms`],
              ["Pkt loss", `${f.current_packet_loss_pct.toFixed(1)}%`],
            ].map(([label, value]) => (
              <div key={label} className="flex items-center justify-between rounded-lg bg-white/5 px-2 py-1.5">
                <span className="text-muted-foreground">{label}</span>
                <span className="font-mono font-semibold">{value}</span>
              </div>
            ))}
          </div>

          {/* Top 3 SHAP drivers */}
          {f.top_drivers.length > 0 && (
            <div className="space-y-1">
              <p className="text-[10px] text-muted-foreground/60">Top drivers</p>
              {f.top_drivers.slice(0, 3).map((d, i) => (
                <DriverChip key={i} d={d} />
              ))}
            </div>
          )}

          <p className="text-[10px] text-muted-foreground/50 italic">
            {f.model_type} · conf {(f.confidence_score * 100).toFixed(0)}% ·
            {new Date(f.forecasted_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
          </p>
        </div>
      )}
    </div>
  );
}
