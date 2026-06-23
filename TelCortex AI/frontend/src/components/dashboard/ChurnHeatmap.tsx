"use client";

import { useCallback, useEffect, useState } from "react";
import {
  BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, Cell,
} from "recharts";
import { Flame, RefreshCw, Grid3x3, BarChart3 } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useApi } from "@/hooks/useApi";
import { useOperatorContext } from "@/contexts/OperatorContext";
import type { ChurnSubscribersResponse, SubscriberChurnScore } from "@/lib/churn-types";

// --------------------------------------------------------------------------- //

const BUCKET_LABELS = [
  "0-10%", "10-20%", "20-30%", "30-40%", "40-50%",
  "50-60%", "60-70%", "70-80%", "80-90%", "90-100%",
];

function bucketIndex(prob: number): number {
  return Math.min(9, Math.floor(prob * 10));
}

function bucketColor(bucketIdx: number): string {
  const colors = [
    "#22c55e", "#4ade80", "#84cc16", "#a3e635",
    "#eab308", "#f59e0b", "#f97316", "#ef4444",
    "#dc2626", "#b91c1c",
  ];
  return colors[bucketIdx] ?? "#6b7280";
}

function tierColor(tier: string): string {
  return (
    tier === "critical" ? "#ef4444" :
    tier === "high"     ? "#f97316" :
    tier === "medium"   ? "#eab308" :
                          "#22c55e"
  );
}

function probToOpacity(prob: number): number {
  return 0.3 + prob * 0.7;
}

// --------------------------------------------------------------------------- //

type ViewMode = "histogram" | "grid";

// --------------------------------------------------------------------------- //

function HistogramView({ items }: { items: SubscriberChurnScore[] }) {
  const buckets = Array(10).fill(0) as number[];
  for (const s of items) buckets[bucketIndex(s.churn_probability)]++;

  const data = BUCKET_LABELS.map((label, i) => ({
    label,
    count: buckets[i],
    color: bucketColor(i),
    risk: i >= 7 ? "high" : i >= 5 ? "medium" : "low",
  }));

  const maxCount = Math.max(...data.map(d => d.count), 1);

  return (
    <div className="space-y-2">
      <p className="text-[10px] text-muted-foreground">
        Subscribers per churn probability bucket (10% intervals)
      </p>
      <ResponsiveContainer width="100%" height={180}>
        <BarChart data={data} margin={{ left: 0, right: 8, top: 4, bottom: 0 }}>
          <XAxis
            dataKey="label"
            tick={{ fontSize: 9, fill: "hsl(215, 20%, 55%)" }}
            interval={0}
            angle={-30}
            textAnchor="end"
            height={40}
          />
          <YAxis
            tick={{ fontSize: 9, fill: "hsl(215, 20%, 55%)" }}
            allowDecimals={false}
            domain={[0, maxCount + 1]}
          />
          <Tooltip
            content={({ active, payload }) => {
              if (!active || !payload?.length) return null;
              const d = payload[0].payload as { label: string; count: number; color: string };
              return (
                <div className="glass rounded-lg px-3 py-2 text-xs border border-border/50">
                  <p className="font-medium text-foreground">{d.label} probability</p>
                  <p style={{ color: d.color }}>{d.count} subscriber{d.count !== 1 ? "s" : ""}</p>
                </div>
              );
            }}
          />
          <Bar dataKey="count" radius={[3, 3, 0, 0]}>
            {data.map((entry, i) => (
              <Cell key={i} fill={entry.color} opacity={0.85} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>

      {/* Legend */}
      <div className="flex items-center gap-4 text-[10px] text-muted-foreground justify-center">
        <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-sm bg-emerald-500 inline-block" /> Low risk</span>
        <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-sm bg-yellow-500 inline-block" /> Medium</span>
        <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-sm bg-orange-500 inline-block" /> High</span>
        <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-sm bg-red-600 inline-block"  /> Critical</span>
      </div>
    </div>
  );
}

// --------------------------------------------------------------------------- //

function GridView({ items }: { items: SubscriberChurnScore[] }) {
  const sorted = [...items].sort((a, b) => b.churn_probability - a.churn_probability);
  const display = sorted.slice(0, 80);

  return (
    <div className="space-y-2">
      <p className="text-[10px] text-muted-foreground">
        Top {display.length} scored subscribers -  color intensity = churn probability
      </p>
      <div
        className="flex flex-wrap gap-1"
        role="grid"
        aria-label="Subscriber churn heatmap"
      >
        {display.map((s) => {
          const pct = Math.round(s.churn_probability * 100);
          const color = tierColor(s.risk_tier);
          const opacity = probToOpacity(s.churn_probability);
          return (
            <div
              key={s.id}
              title={`${s.subscriber_id} · ${pct}% · ${s.risk_tier}`}
              className="w-5 h-5 rounded-sm cursor-default transition-transform hover:scale-125 hover:z-10 relative"
              style={{ backgroundColor: color, opacity }}
            />
          );
        })}
      </div>
      <div className="flex items-center gap-4 text-[10px] text-muted-foreground">
        <span className="flex items-center gap-1">
          <span className="w-2 h-2 rounded-sm bg-red-500 inline-block opacity-30" /> Low prob
        </span>
        <span className="flex items-center gap-1">
          <span className="w-2 h-2 rounded-sm bg-red-500 inline-block opacity-100" /> High prob
        </span>
        <span className="ml-auto">Hover for details</span>
      </div>
    </div>
  );
}

// --------------------------------------------------------------------------- //
// Main component                                                      //
// --------------------------------------------------------------------------- //

interface ChurnHeatmapProps { refreshKey?: number }

export default function ChurnHeatmap({ refreshKey }: ChurnHeatmapProps) {
  const { operatorId } = useOperatorContext();
  const [view, setView] = useState<ViewMode>("histogram");

  const { data, loading, error, execute } = useApi<ChurnSubscribersResponse>();

  const load = useCallback(() => {
    execute(`/api/churn/subscribers?operator_id=${operatorId}&threshold=0&page=1&per_page=200`);
  }, [operatorId, execute]);

  useEffect(() => { load(); }, [load, refreshKey]); // eslint-disable-line react-hooks/exhaustive-deps

  const items = data?.items ?? [];
  const hasData = items.length > 0;

  const criticalCount = items.filter(s => s.risk_tier === "critical").length;
  const avgProb = hasData ? items.reduce((s, i) => s + i.churn_probability, 0) / items.length : 0;

  return (
    <Card className="glass border-white/10">
      <CardHeader className="pb-3">
        <div className="flex items-center justify-between gap-3 flex-wrap">
          <CardTitle className="text-sm flex items-center gap-2">
            <Flame className="h-4 w-4 text-orange-400" />
            Subscriber Churn Heatmap
            {hasData && (
              <span className="text-xs font-normal text-muted-foreground ml-1">
                {items.length} scored · avg&nbsp;
                <span className="text-orange-400 font-semibold">{(avgProb * 100).toFixed(1)}%</span>
                {criticalCount > 0 && (
                  <> · <span className="text-red-400 font-semibold">{criticalCount} critical</span></>
                )}
              </span>
            )}
          </CardTitle>
          <div className="flex items-center gap-2">
            {/* View toggle */}
            <div className="flex gap-1 p-0.5 rounded-lg bg-white/5 border border-white/10">
              <button
                onClick={() => setView("histogram")}
                className={`flex items-center gap-1 px-2.5 py-1 rounded-md text-xs transition-all
                  ${view === "histogram" ? "bg-white/15 text-foreground" : "text-muted-foreground hover:text-foreground"}`}
              >
                <BarChart3 className="h-3 w-3" /> Histogram
              </button>
              <button
                onClick={() => setView("grid")}
                className={`flex items-center gap-1 px-2.5 py-1 rounded-md text-xs transition-all
                  ${view === "grid" ? "bg-white/15 text-foreground" : "text-muted-foreground hover:text-foreground"}`}
              >
                <Grid3x3 className="h-3 w-3" /> Grid
              </button>
            </div>
            <button onClick={() => load()} className="p-1.5 rounded-lg hover:bg-white/10 transition-colors" title="Refresh">
              <RefreshCw className={`h-3.5 w-3.5 text-muted-foreground ${loading ? "animate-spin" : ""}`} />
            </button>
          </div>
        </div>
      </CardHeader>

      <CardContent>
        {loading && !data ? (
          <Skeleton className="h-48 w-full rounded-xl" />
        ) : error || !hasData ? (
          <div className="flex flex-col items-center justify-center py-12 gap-3 text-center">
            <Flame className="h-8 w-8 text-muted-foreground opacity-30" />
            <div>
              <p className="text-sm text-muted-foreground">No scored subscribers yet</p>
              <p className="text-xs text-muted-foreground opacity-70 mt-1">
                Train the model to generate churn probability scores
              </p>
            </div>
          </div>
        ) : (
          view === "histogram"
            ? <HistogramView items={items} />
            : <GridView items={items} />
        )}
      </CardContent>
    </Card>
  );
}
