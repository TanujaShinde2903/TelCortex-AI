"use client";

import { useEffect, useState } from "react";
import { Signal, PhoneOff, Volume2, Wifi, Info } from "lucide-react";
import { LineChart, Line, ResponsiveContainer, Tooltip as RechartsTooltip } from "recharts";
import { apiFetch } from "@/lib/utils";

interface FHSData {
  score: number;
  grade: string;
  trend: { date: string; score: number }[];
  top_risk_driver: string;
  breakdown: Record<string, number>;
}

interface KPIValue {
  value: number;
  unit: string;
  grade: "green" | "amber" | "red";
  label: string;
  description: string;
  available_towers?: number;
  total_towers?: number;
}

interface TelecomKPIs {
  hours: number;
  total_voice_records: number;
  cssr: KPIValue;
  tch_drop_rate: KPIValue;
  mos: KPIValue;
  availability: KPIValue;
  computed_at: string;
}

const GRADE_COLORS: Record<string, { bg: string; border: string; text: string; ring: string; dot: string }> = {
  green: {
    bg: "from-emerald-500/15 to-emerald-500/5",
    border: "border-emerald-500/30",
    text: "text-emerald-400",
    ring: "ring-emerald-500/40",
    dot: "bg-emerald-400",
  },
  amber: {
    bg: "from-amber-500/15 to-amber-500/5",
    border: "border-amber-500/30",
    text: "text-amber-400",
    ring: "ring-amber-500/40",
    dot: "bg-amber-400",
  },
  red: {
    bg: "from-red-500/15 to-red-500/5",
    border: "border-red-500/30",
    text: "text-red-400",
    ring: "ring-red-500/40",
    dot: "bg-red-400",
  },
};

const GRADE_LABELS: Record<string, string> = {
  green: "On Target",
  amber: "Watch",
  red: "Breach",
};

export default function TelecomKPIBar({ refreshKey }: { refreshKey?: number }) {
  const [data, setData] = useState<TelecomKPIs | null>(null);
  const [loading, setLoading] = useState(true);
  const [fhs, setFhs] = useState<FHSData | null>(null);

  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      try {
        const json = await apiFetch<TelecomKPIs>("/api/metrics/telecom-kpis?hours=1");
        if (!cancelled) {
          setData(json.data ?? null);
          setLoading(false);
        }
      } catch {
        if (!cancelled) setLoading(false);
      }
    };
    load();
    const interval = setInterval(load, 15000);
    return () => {
      cancelled = true;
      clearInterval(interval);
    };
  }, [refreshKey]);

  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      try {
        const json = await apiFetch<FHSData>("/api/metrics/financial-health-score");
        if (!cancelled) setFhs(json.data ?? null);
      } catch { /* silent */ }
    };
    load();
    const iv = setInterval(load, 30000);
    return () => { cancelled = true; clearInterval(iv); };
  }, [refreshKey]);

  const fhsColorKey =
    fhs && fhs.score >= 80 ? "green" : fhs && fhs.score >= 60 ? "amber" : "red";
  const fhsColors = GRADE_COLORS[fhsColorKey];

  if (loading || !data) {
    return (
      <div className="flex flex-col gap-3">
        {/* FHS skeleton */}
        <div className="h-24 rounded-xl bg-muted/15 border border-border/20 animate-pulse" />
        <div className="rounded-xl border border-border/35 bg-card/20 p-4">
          <p className="text-[10px] font-bold uppercase tracking-wider text-muted-foreground mb-3">
            Industry KPIs · Last 1h
          </p>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
            {[1, 2, 3, 4].map((i) => (
              <div key={i} className="h-20 rounded-lg bg-muted/15 border border-border/20 animate-pulse" />
            ))}
          </div>
        </div>
      </div>
    );
  }

  const kpis = [
    { key: "cssr", icon: <Signal className="h-3.5 w-3.5" />, data: data.cssr, format: (v: number) => `${v.toFixed(2)}` },
    { key: "tch_drop_rate", icon: <PhoneOff className="h-3.5 w-3.5" />, data: data.tch_drop_rate, format: (v: number) => `${v.toFixed(2)}` },
    { key: "mos", icon: <Volume2 className="h-3.5 w-3.5" />, data: data.mos, format: (v: number) => `${v.toFixed(2)}` },
    { key: "availability", icon: <Wifi className="h-3.5 w-3.5" />, data: data.availability, format: (v: number) => `${v.toFixed(2)}` },
  ];

  return (
    <div className="flex flex-col gap-3">
      {/* Financial Health Score card */}
      {fhs && (
        <div
          title="Telecom Financial Health Score — composite of revenue, fraud, QoS, and churn risk"
          className={`rounded-xl border bg-gradient-to-br ${fhsColors.bg} ${fhsColors.border} p-4`}
        >
          <div className="flex items-start justify-between gap-4">
            {/* Left: score + grade */}
            <div className="flex flex-col gap-1 min-w-0">
              <p className="text-[10px] font-bold uppercase tracking-wider text-foreground/70">
                Financial Health Score
              </p>
              <div className="flex items-end gap-2">
                <span className={`text-5xl font-black tabular-nums leading-none ${fhsColors.text}`}>
                  {Math.round(fhs.score)}
                </span>
                <span className={`text-[10px] font-bold mb-1 ${fhsColors.text} opacity-70`}>/100</span>
                <span
                  className={`ml-1 mb-1 inline-flex h-6 w-6 items-center justify-center rounded-md border ${fhsColors.border} text-sm font-black ${fhsColors.text}`}
                >
                  {fhs.grade}
                </span>
              </div>
              <p className="text-[9px] text-muted-foreground truncate">
                Top risk driver:{" "}
                <span className={`font-semibold ${fhsColors.text}`}>
                  {fhs.top_risk_driver.replace(/_/g, " ")}
                </span>
              </p>
            </div>

            {/* Right: sparkline */}
            <div className="flex-1 min-w-0 h-14">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={fhs.trend} margin={{ top: 4, right: 4, bottom: 4, left: 4 }}>
                  <RechartsTooltip
                    contentStyle={{
                      background: "hsl(var(--popover))",
                      border: "1px solid hsl(var(--border))",
                      borderRadius: "6px",
                      fontSize: "10px",
                      padding: "4px 8px",
                    }}
                    labelStyle={{ color: "hsl(var(--muted-foreground))", fontSize: "9px" }}
                    formatter={(val: number) => [val.toFixed(1), "FHS"]}
                  />
                  <Line
                    type="monotone"
                    dataKey="score"
                    dot={false}
                    strokeWidth={2}
                    stroke={
                      fhsColorKey === "green"
                        ? "#34d399"
                        : fhsColorKey === "amber"
                        ? "#fbbf24"
                        : "#f87171"
                    }
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>
      )}

      {/* Industry KPI bar */}
      <div className="rounded-xl border border-border/35 bg-card/20 p-4">
        <div className="flex items-center justify-between mb-3">
          <div className="flex items-center gap-2">
            <p className="text-[10px] font-bold uppercase tracking-wider text-foreground/80">
              Industry KPIs
            </p>
            <span className="text-[9px] text-muted-foreground">
              · Last 1h · {data.total_voice_records.toLocaleString()} voice records
            </span>
          </div>
          <div className="group relative">
            <Info className="h-3 w-3 text-muted-foreground/60 cursor-help" />
            <div className="absolute right-0 top-5 z-10 w-64 rounded-lg bg-popover border border-border/40 p-2 text-[9px] text-muted-foreground hidden group-hover:block">
              CSSR, TCH Drop, MOS and Network Availability — the four KPIs every NOC tracks on wall monitors. Thresholds match industry benchmarks (Airtel/Jio/Vodafone Idea).
            </div>
          </div>
        </div>

        <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
          {kpis.map(({ key, icon, data: kpi, format }) => {
            const colors = GRADE_COLORS[kpi.grade];
            return (
              <div
                key={key}
                className={`rounded-lg border bg-gradient-to-br ${colors.bg} ${colors.border} p-3 relative overflow-hidden`}
              >
                <div className="flex items-center justify-between mb-1.5">
                  <div className="flex items-center gap-1.5">
                    <span className={colors.text}>{icon}</span>
                    <p className="text-[10px] font-semibold text-foreground/80 truncate">
                      {kpi.label}
                    </p>
                  </div>
                  <span className={`h-1.5 w-1.5 rounded-full ${colors.dot}`} />
                </div>

                <div className="flex items-baseline gap-1">
                  <p className={`text-xl font-bold tabular-nums ${colors.text}`}>
                    {format(kpi.value)}
                  </p>
                  <span className={`text-[10px] ${colors.text} opacity-70`}>{kpi.unit}</span>
                </div>

                <div className="flex items-center justify-between mt-1">
                  <p className="text-[9px] text-muted-foreground truncate">{kpi.description}</p>
                  <span className={`text-[9px] font-bold ${colors.text} uppercase tracking-wider`}>
                    {GRADE_LABELS[kpi.grade]}
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
