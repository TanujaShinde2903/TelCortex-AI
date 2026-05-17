"use client";

import { useEffect, useRef, useState } from "react";
import { ShieldCheck, TrendingUp, UserCheck, IndianRupee, RefreshCw, Info, X } from "lucide-react";
import {
  AreaChart,
  Area,
  ResponsiveContainer,
  Tooltip as RechartsTooltip,
  XAxis,
} from "recharts";
import { apiFetch } from "@/lib/utils";

interface ImpactData {
  fraud_prevented_inr: number;
  revenue_recovered_inr: number;
  churn_averted_inr: number;
  total_saved_inr: number;
  trend: { date: string; total_inr: number }[];
  hours: number;
  computed_at: string;
}

function formatInr(value: number): string {
  if (value >= 10_000_000) return `₹${(value / 10_000_000).toFixed(1)}Cr`;
  if (value >= 100_000) return `₹${(value / 100_000).toFixed(1)}L`;
  if (value >= 1_000) return `₹${(value / 1_000).toFixed(1)}K`;
  return `₹${Math.round(value).toLocaleString("en-IN")}`;
}

const METRICS = [
  {
    key: "fraud_prevented_inr" as const,
    label: "Fraud Prevented",
    sublabel: "10× blocked future losses",
    icon: ShieldCheck,
    color: "text-red-400",
    bg: "from-red-500/15 to-red-500/5",
    border: "border-red-500/30",
  },
  {
    key: "revenue_recovered_inr" as const,
    label: "Revenue Recovered",
    sublabel: "Billing leakage corrected",
    icon: IndianRupee,
    color: "text-amber-400",
    bg: "from-amber-500/15 to-amber-500/5",
    border: "border-amber-500/30",
  },
  {
    key: "churn_averted_inr" as const,
    label: "Churn Averted",
    sublabel: "Annual ARPU × at-risk subs",
    icon: UserCheck,
    color: "text-emerald-400",
    bg: "from-emerald-500/15 to-emerald-500/5",
    border: "border-emerald-500/30",
  },
];

const SUMMARY_ITEMS = [
  {
    color: "text-red-400",
    label: "Fraud Prevented",
    calc: "Each fraud alert's estimated exposure × 10 (prevention multiplier). Blocking one fraud event averts ~10× its face value in repeat and downstream losses.",
  },
  {
    color: "text-amber-400",
    label: "Revenue Recovered",
    calc: "Direct billing leakage corrected by the Revenue Leakage agent — sum of estimated_loss from resolved revenue alerts over the last 7 days.",
  },
  {
    color: "text-emerald-400",
    label: "Churn Averted",
    calc: "Risk % (derived from alert severity) × impacted subscribers × annual ARPU. Reflects the lifetime revenue preserved by catching at-risk subscribers early.",
  },
  {
    color: "text-teal-400",
    label: "Total Saved",
    calc: "Sum of all three components above. Represents the aggregate financial impact delivered by TelCortex AI agents over the selected window.",
  },
];

export default function ImpactLedger({ refreshKey }: { refreshKey?: number }) {
  const [data, setData] = useState<ImpactData | null>(null);
  const [loading, setLoading] = useState(true);
  const [infoOpen, setInfoOpen] = useState(false);
  const infoRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      try {
        const res = await apiFetch<ImpactData>("/api/metrics/impact-ledger?hours=168");
        if (!cancelled) {
          setData(res.data);
          setLoading(false);
        }
      } catch {
        if (!cancelled) setLoading(false);
      }
    };
    load();
    const interval = setInterval(load, 60_000);
    return () => {
      cancelled = true;
      clearInterval(interval);
    };
  }, [refreshKey]);

  useEffect(() => {
    const handler = (e: MouseEvent) => {
      if (infoRef.current && !infoRef.current.contains(e.target as Node)) {
        setInfoOpen(false);
      }
    };
    if (infoOpen) document.addEventListener("mousedown", handler);
    return () => document.removeEventListener("mousedown", handler);
  }, [infoOpen]);

  const chartData = (data?.trend ?? []).map((d) => ({
    date: d.date.slice(5),
    value: d.total_inr,
  }));

  const totalFormatted = data ? formatInr(data.total_saved_inr) : "—";

  return (
    <div className="glass rounded-xl border border-border/35 bg-card/20 p-4 space-y-3">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <TrendingUp className="h-4 w-4 text-teal-400" />
          <p className="text-[11px] font-bold uppercase tracking-wider text-muted-foreground">
            AI Impact Ledger · Last 7 Days
          </p>
          {/* Info icon */}
          <div className="relative" ref={infoRef}>
            <button
              onClick={() => setInfoOpen((v) => !v)}
              className="flex items-center justify-center h-4 w-4 rounded-full text-muted-foreground hover:text-teal-400 transition-colors"
              aria-label="How are these values calculated?"
            >
              <Info className="h-3.5 w-3.5" />
            </button>

            {infoOpen && (
              <div className="absolute left-0 top-6 z-50 w-72 rounded-xl border border-border/50 bg-card shadow-2xl p-3.5 space-y-3">
                {/* Popover header */}
                <div className="flex items-center justify-between">
                  <p className="text-[11px] font-bold text-foreground uppercase tracking-wide">How values are calculated</p>
                  <button onClick={() => setInfoOpen(false)} className="text-muted-foreground hover:text-foreground">
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>
                <div className="space-y-2.5">
                  {SUMMARY_ITEMS.map(({ color, label, calc }) => (
                    <div key={label} className="space-y-0.5">
                      <p className={`text-[11px] font-semibold ${color}`}>{label}</p>
                      <p className="text-[10px] text-muted-foreground leading-relaxed">{calc}</p>
                    </div>
                  ))}
                </div>
                <p className="text-[9px] text-muted-foreground/60 border-t border-border/30 pt-2">
                  Values refresh every 60 s · Window: last 7 days
                </p>
              </div>
            )}
          </div>
        </div>
        <div className="flex items-center gap-1.5">
          {loading && <RefreshCw className="h-3 w-3 text-muted-foreground animate-spin" />}
          <span className="text-xs font-semibold text-teal-400">{totalFormatted} saved</span>
        </div>
      </div>

      {/* KPI cards */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
        {METRICS.map(({ key, label, sublabel, icon: Icon, color, bg, border }) => {
          const val = data ? data[key] : null;
          return (
            <div
              key={key}
              className={`rounded-lg border ${border} bg-gradient-to-br ${bg} p-3 flex items-start gap-2.5`}
            >
              <div className={`mt-0.5 shrink-0 ${color}`}>
                <Icon className="h-4 w-4" />
              </div>
              <div className="min-w-0">
                <p className={`text-base font-bold ${color}`}>
                  {val !== null ? formatInr(val) : "—"}
                </p>
                <p className="text-[10px] font-semibold text-foreground leading-tight">{label}</p>
                <p className="text-[9px] text-muted-foreground leading-tight">{sublabel}</p>
              </div>
            </div>
          );
        })}
      </div>

      {/* 7-day sparkline trend */}
      {chartData.length > 1 && (
        <div className="h-[52px] w-full">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={chartData} margin={{ top: 2, right: 0, left: 0, bottom: 0 }}>
              <defs>
                <linearGradient id="impactGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#14b8a6" stopOpacity={0.3} />
                  <stop offset="95%" stopColor="#14b8a6" stopOpacity={0} />
                </linearGradient>
              </defs>
              <XAxis dataKey="date" hide />
              <RechartsTooltip
                contentStyle={{
                  background: "hsl(var(--card))",
                  border: "1px solid hsl(var(--border))",
                  borderRadius: "6px",
                  fontSize: "10px",
                  color: "hsl(var(--foreground))",
                }}
                formatter={(v: number) => [formatInr(v), "Saved"]}
                labelStyle={{ color: "hsl(var(--muted-foreground))" }}
              />
              <Area
                type="monotone"
                dataKey="value"
                stroke="#14b8a6"
                strokeWidth={1.5}
                fill="url(#impactGrad)"
                dot={false}
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  );
}
