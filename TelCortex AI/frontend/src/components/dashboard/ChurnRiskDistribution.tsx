"use client";

import { useCallback, useEffect } from "react";
import { PieChart, Pie, Cell, Tooltip, ResponsiveContainer, Legend } from "recharts";
import { PieChart as PieIcon, RefreshCw, Users } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useApi } from "@/hooks/useApi";
import { useOperatorContext } from "@/contexts/OperatorContext";
import type { ChurnSubscribersResponse } from "@/lib/churn-types";

// --------------------------------------------------------------------------- //

const TIER_CONFIG = [
  { key: "critical", label: "Critical", color: "#ef4444", bg: "bg-red-500/15 border-red-500/30",     text: "text-red-400"     },
  { key: "high",     label: "High",     color: "#f97316", bg: "bg-orange-500/15 border-orange-500/30", text: "text-orange-400"  },
  { key: "medium",   label: "Medium",   color: "#eab308", bg: "bg-yellow-500/15 border-yellow-500/30", text: "text-yellow-400"  },
  { key: "low",      label: "Low",      color: "#22c55e", bg: "bg-emerald-500/15 border-emerald-500/30", text: "text-emerald-400" },
] as const;

interface TierCount {
  key: string;
  label: string;
  count: number;
  color: string;
  bg: string;
  text: string;
}


interface ChurnRiskDistributionProps {
  refreshKey?: number;
}

export default function ChurnRiskDistribution({ refreshKey }: ChurnRiskDistributionProps) {
  const { operatorId } = useOperatorContext();

  // Fetch ALL scored subscribers (threshold=0 to get every tier)
  const { data, loading, error, execute } = useApi<ChurnSubscribersResponse>();

  const load = useCallback(() => {
    execute(`/api/churn/subscribers?operator_id=${operatorId}&threshold=0&page=1&per_page=200`);
  }, [operatorId, execute]);

  useEffect(() => { load(); }, [load, refreshKey]); // eslint-disable-line react-hooks/exhaustive-deps

  // Count by tier
  const tierCounts: TierCount[] = TIER_CONFIG.map(t => ({
    ...t,
    count: data?.items.filter(s => s.risk_tier === t.key).length ?? 0,
  }));

  const total = data?.total ?? 0;

  const pieData = tierCounts
    .filter(t => t.count > 0)
    .map(t => ({ name: t.label, value: t.count, color: t.color }));

  return (
    <Card className="glass border-white/10">
      <CardHeader className="pb-3">
        <div className="flex items-center justify-between gap-3">
          <CardTitle className="text-sm flex items-center gap-2">
            <PieIcon className="h-4 w-4 text-rose-400" />
            Risk Distribution
          </CardTitle>
          <button onClick={() => load()} className="p-1.5 rounded-lg hover:bg-white/10 transition-colors" title="Refresh">
            <RefreshCw className={`h-3.5 w-3.5 text-muted-foreground ${loading ? "animate-spin" : ""}`} />
          </button>
        </div>
      </CardHeader>

      <CardContent>
        {loading && !data ? (
          <div className="space-y-3">
            <Skeleton className="h-40 w-full rounded-xl" />
            <div className="grid grid-cols-2 gap-2">
              {[...Array(4)].map((_, i) => <Skeleton key={i} className="h-14 rounded-lg" />)}
            </div>
          </div>
        ) : error || total === 0 ? (
          <div className="flex flex-col items-center justify-center py-10 gap-3 text-center">
            <Users className="h-8 w-8 text-muted-foreground opacity-30" />
            <div>
              <p className="text-sm text-muted-foreground">No scored subscribers</p>
              <p className="text-xs text-muted-foreground opacity-70 mt-1">
                Train the model and score CDR data to see distribution
              </p>
            </div>
          </div>
        ) : (
          <div className="space-y-4">
            {/* Donut chart */}
            <div className="relative">
              <ResponsiveContainer width="100%" height={200}>
                <PieChart>
                  <Pie
                    data={pieData}
                    cx="50%" cy="50%"
                    innerRadius={58} outerRadius={86}
                    paddingAngle={3}
                    dataKey="value"
                    strokeWidth={0}
                  >
                    {pieData.map((entry, i) => (
                      <Cell key={i} fill={entry.color} opacity={0.9} />
                    ))}
                  </Pie>
                  {/* Custom center label via foreignObject workaround */}
                  <text x="50%" y="50%" textAnchor="middle" dominantBaseline="middle">
                    <tspan x="50%" dy="-8" fontSize={20} fontWeight="700" fill="hsl(215, 20%, 88%)">{total}</tspan>
                    <tspan x="50%" dy="18" fontSize={10} fill="hsl(215, 20%, 55%)">scored</tspan>
                  </text>
                  <Tooltip
                    content={({ active, payload }) => {
                      if (!active || !payload?.length) return null;
                      const d = payload[0];
                      const pct = total > 0 ? ((d.value as number) / total * 100).toFixed(1) : "0";
                      return (
                        <div className="glass rounded-lg px-3 py-2 text-xs border border-border/50">
                          <p style={{ color: d.payload.color }} className="font-medium">{d.name}</p>
                          <p className="text-foreground">{d.value} subscribers ({pct}%)</p>
                        </div>
                      );
                    }}
                  />
                  <Legend
                    iconType="circle" iconSize={8}
                    formatter={(value) => (
                      <span style={{ fontSize: 11, color: "hsl(215, 20%, 65%)" }}>{value}</span>
                    )}
                  />
                </PieChart>
              </ResponsiveContainer>
            </div>

            {/* Tier count cards */}
            <div className="grid grid-cols-2 gap-2">
              {tierCounts.map(t => {
                const pct = total > 0 ? (t.count / total * 100).toFixed(0) : "0";
                return (
                  <div key={t.key} className={`rounded-xl border p-3 flex items-center gap-3 ${t.bg}`}>
                    <div className={`w-2.5 h-2.5 rounded-full flex-shrink-0`} style={{ backgroundColor: t.color }} />
                    <div className="min-w-0">
                      <p className={`text-base font-bold tabular-nums ${t.text}`}>{t.count}</p>
                      <p className="text-[10px] text-muted-foreground truncate">{t.label} · {pct}%</p>
                    </div>
                  </div>
                );
              })}
            </div>

            {/* Stacked bar */}
            <div className="space-y-1">
              <p className="text-[10px] text-muted-foreground">Risk tier breakdown</p>
              <div className="flex h-2 rounded-full overflow-hidden">
                {TIER_CONFIG.map(t => {
                  const count = tierCounts.find(tc => tc.key === t.key)?.count ?? 0;
                  const pct = total > 0 ? (count / total * 100) : 0;
                  if (pct === 0) return null;
                  return (
                    <div
                      key={t.key}
                      style={{ width: `${pct}%`, backgroundColor: t.color }}
                      title={`${t.label}: ${count} (${pct.toFixed(0)}%)`}
                    />
                  );
                })}
              </div>
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
