"use client";

import { useCallback, useEffect } from "react";
import {
  TrendingDown, Users, AlertTriangle, DollarSign,
  Loader2, RefreshCw, Target, Zap,
} from "lucide-react";
import {
  BarChart, Bar, XAxis, YAxis, Tooltip,
  ResponsiveContainer, Cell,
} from "recharts";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useApi } from "@/hooks/useApi";
import { useOperatorContext } from "@/contexts/OperatorContext";
import type { ChurnOutlookResponse } from "@/lib/churn-types";

// --------------------------------------------------------------------------- //
// Helpers                                                              //
// --------------------------------------------------------------------------- //

function fmt(n: number, decimals = 0): string {
  return n.toLocaleString(undefined, {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });
}

function fmtCurrency(n: number): string {
  if (n >= 1_000_000) return `,${(n / 1_000_000).toFixed(2)}M`;
  if (n >= 1_000)     return `,${(n / 1_000).toFixed(1)}K`;
  return `,${fmt(n)}`;
}

// --------------------------------------------------------------------------- //
// KPI Card                                                             //
// --------------------------------------------------------------------------- //

interface KpiCardProps {
  label: string;
  value: string;
  sub?: string;
  icon: React.ElementType;
  color: string;
  loading: boolean;
}

function KpiCard({ label, value, sub, icon: Icon, color, loading }: KpiCardProps) {
  return (
    <div className="glass rounded-xl p-4 border border-white/10 flex flex-col gap-2 min-w-0">
      <div className="flex items-center justify-between">
        <span className="text-xs text-muted-foreground font-medium truncate">{label}</span>
        <div className={`p-1.5 rounded-lg bg-white/5 ${color}`}>
          <Icon className="h-3.5 w-3.5" />
        </div>
      </div>
      {loading ? (
        <Skeleton className="h-7 w-24" />
      ) : (
        <div>
          <span className={`text-2xl font-bold tabular-nums ${color}`}>{value}</span>
          {sub && <p className="text-xs text-muted-foreground mt-0.5">{sub}</p>}
        </div>
      )}
    </div>
  );
}

// --------------------------------------------------------------------------- //
// Custom tooltip for the bar chart                                     //
// --------------------------------------------------------------------------- //

function DriversTooltip({ active, payload }: { active?: boolean; payload?: { payload: { feature: string; impact_pct: number } }[] }) {
  if (!active || !payload?.length) return null;
  const d = payload[0].payload;
  return (
    <div className="glass border border-white/10 rounded-lg px-3 py-2 text-xs shadow-xl">
      <p className="font-semibold text-foreground mb-0.5">{d.feature.replace(/_/g, " ")}</p>
      <p className="text-violet-400">{d.impact_pct}% of aggregate SHAP impact</p>
    </div>
  );
}

// --------------------------------------------------------------------------- //
// Bar colour gradient by rank                                          //
// --------------------------------------------------------------------------- //
const BAR_COLOURS = ["#a78bfa", "#818cf8", "#6366f1", "#4f46e5", "#4338ca"];

// --------------------------------------------------------------------------- //
// Main component                                                       //
// --------------------------------------------------------------------------- //

interface ChurnOutlookProps {
  refreshKey: number;
}

export default function ChurnOutlook({ refreshKey }: ChurnOutlookProps) {
  const { operatorId } = useOperatorContext();
  const { data, loading, error, execute } = useApi<ChurnOutlookResponse>();

  const load = useCallback(() => {
    execute(`/api/churn/outlook?operator_id=${operatorId}`);
  }, [operatorId, execute]);

  useEffect(() => { load(); }, [load, refreshKey]);

  const d = data;

  // Prepare bar-chart data (longest label first is handled by horizontal bars)
  const chartData = (d?.top_churn_drivers ?? []).map(item => ({
    feature: item.feature.replace(/_/g, " "),
    impact_pct: item.impact_pct,
  }));

  return (
    <Card className="glass border-white/10">
      <CardHeader className="pb-3">
        <div className="flex items-center justify-between flex-wrap gap-2">
          <CardTitle className="text-sm font-semibold flex items-center gap-2">
            <TrendingDown className="h-4 w-4 text-violet-400" />
            Churn Outlook
            <span className="text-xs font-normal text-muted-foreground">
              -  30-day forward view
            </span>
          </CardTitle>

          <div className="flex items-center gap-2">
            {d?.recommended_focus && (
              <span className="flex items-center gap-1.5 text-xs px-2.5 py-1 rounded-full bg-violet-500/15 text-violet-400 border border-violet-500/30 font-medium">
                <Zap className="h-3 w-3" />
                Focus: {d.recommended_focus}
              </span>
            )}
            <button
              onClick={load}
              disabled={loading}
              className="p-1.5 rounded-lg text-muted-foreground hover:text-foreground hover:bg-white/5 transition-colors disabled:opacity-50"
              title="Refresh"
            >
              {loading
                ? <Loader2 className="h-3.5 w-3.5 animate-spin" />
                : <RefreshCw className="h-3.5 w-3.5" />
              }
            </button>
          </div>
        </div>
      </CardHeader>

      <CardContent className="space-y-5">
        {/* Error state "-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"- */}
        {error && !loading && (
          <div className="flex items-center gap-2 text-xs text-amber-400 bg-amber-500/10 border border-amber-500/20 rounded-lg px-3 py-2">
            <AlertTriangle className="h-3.5 w-3.5 flex-shrink-0" />
            {error}
          </div>
        )}

        {/* KPI row "-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"- */}
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          <KpiCard
            label="Expected Churners (30d)"
            value={loading ? "-" : fmt(d?.expected_churners_30d ?? 0, 1)}
            sub="sum of churn probabilities"
            icon={TrendingDown}
            color="text-rose-400"
            loading={loading}
          />
          <KpiCard
            label="Revenue at Risk"
            value={loading ? "-" : fmtCurrency(d?.revenue_at_risk ?? 0)}
            sub="high-risk - avg billing - 30d"
            icon={DollarSign}
            color="text-amber-400"
            loading={loading}
          />
          <KpiCard
            label="High-Risk Subscribers"
            value={loading ? "-" : fmt(d?.high_risk_subscribers ?? 0)}
            sub="risk tier: high or critical"
            icon={AlertTriangle}
            color="text-orange-400"
            loading={loading}
          />
          <KpiCard
            label="Total Scored"
            value={loading ? "-" : fmt(d?.total_subscribers ?? 0)}
            sub="subscribers in scoring table"
            icon={Users}
            color="text-teal-400"
            loading={loading}
          />
        </div>

        {/* Top churn drivers "-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"-"- */}
        <div>
          <div className="flex items-center gap-2 mb-3">
            <Target className="h-3.5 w-3.5 text-violet-400" />
            <span className="text-xs font-semibold text-foreground">Top Churn Drivers</span>
            <span className="text-xs text-muted-foreground">
              -  aggregated SHAP impact across high-risk subscribers
            </span>
          </div>

          {loading ? (
            <div className="space-y-2">
              {[1, 2, 3].map(i => <Skeleton key={i} className="h-6 w-full" />)}
            </div>
          ) : chartData.length === 0 ? (
            <p className="text-xs text-muted-foreground py-4 text-center">
              No SHAP data available -  score subscribers first.
            </p>
          ) : (
            <ResponsiveContainer width="100%" height={chartData.length * 36 + 16}>
              <BarChart
                data={chartData}
                layout="vertical"
                margin={{ top: 0, right: 40, left: 0, bottom: 0 }}
              >
                <XAxis
                  type="number"
                  domain={[0, 100]}
                  tick={{ fontSize: 10, fill: "var(--muted-foreground)" }}
                  tickFormatter={v => `${v}%`}
                  axisLine={false}
                  tickLine={false}
                />
                <YAxis
                  type="category"
                  dataKey="feature"
                  width={160}
                  tick={{ fontSize: 11, fill: "var(--foreground)" }}
                  axisLine={false}
                  tickLine={false}
                />
                <Tooltip content={<DriversTooltip />} cursor={{ fill: "rgba(255,255,255,0.04)" }} />
                <Bar dataKey="impact_pct" radius={[0, 4, 4, 0]} maxBarSize={20}>
                  {chartData.map((_, idx) => (
                    <Cell key={idx} fill={BAR_COLOURS[idx % BAR_COLOURS.length]} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          )}
        </div>
      </CardContent>
    </Card>
  );
}
