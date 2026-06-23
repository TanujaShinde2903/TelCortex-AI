"use client";

import { useCallback, useEffect } from "react";
import {
  Users, TrendingUp, TrendingDown, Minus,
  AlertTriangle, Loader2, RefreshCw,
  Headphones, Wifi, Tag, Gift, ArrowUpCircle, Eye, PhoneCall,
} from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useApi } from "@/hooks/useApi";
import { useOperatorContext } from "@/contexts/OperatorContext";
import type { ChurnOutlookCustomer } from "@/lib/churn-types";
import { RISK_TIER_BG } from "@/lib/churn-types";

// --------------------------------------------------------------------------- //
// Helpers                                                              //
// --------------------------------------------------------------------------- //

function ProbBar({ value }: { value: number }) {
  const pct = Math.round(value * 100);
  const color =
    value >= 0.75 ? "bg-red-400" :
    value >= 0.55 ? "bg-orange-400" :
    value >= 0.35 ? "bg-yellow-400" : "bg-emerald-400";
  return (
    <div className="flex items-center gap-2 w-full min-w-[100px]">
      <div className="flex-1 h-1.5 rounded-full bg-white/10 overflow-hidden">
        <div
          className={`h-full rounded-full transition-all duration-500 ${color}`}
          style={{ width: `${pct}%` }}
        />
      </div>
      <span className="text-xs tabular-nums w-8 text-right font-medium">{pct}%</span>
    </div>
  );
}

const RETENTION_CONFIG: Record<string, { label: string; icon: React.ElementType; style: string }> = {
  priority_support:    { label: "Priority Support",   icon: Headphones,    style: "bg-blue-500/15 text-blue-400 border-blue-500/30"     },
  network_improvement: { label: "Network Upgrade",    icon: Wifi,          style: "bg-amber-500/15 text-amber-400 border-amber-500/30"   },
  offer_discount:      { label: "Offer Discount",     icon: Tag,           style: "bg-emerald-500/15 text-emerald-400 border-emerald-500/30" },
  loyalty_bonus:       { label: "Loyalty Bonus",      icon: Gift,          style: "bg-violet-500/15 text-violet-400 border-violet-500/30" },
  plan_upgrade:        { label: "Plan Upgrade",       icon: ArrowUpCircle, style: "bg-teal-500/15 text-teal-400 border-teal-500/30"      },
  proactive_outreach:  { label: "Proactive Outreach", icon: PhoneCall,     style: "bg-pink-500/15 text-pink-400 border-pink-500/30"      },
  monitor:             { label: "Monitor",            icon: Eye,           style: "bg-white/5 text-muted-foreground border-white/10"     },
};

function RetentionChip({ action }: { action: string | null }) {
  const key = action ?? "monitor";
  const cfg = RETENTION_CONFIG[key] ?? RETENTION_CONFIG.monitor;
  const Icon = cfg.icon;
  return (
    <span className={`inline-flex items-center gap-1 text-xs px-2 py-0.5 rounded-full border font-medium ${cfg.style}`}>
      <Icon className="h-3 w-3 flex-shrink-0" />
      {cfg.label}
    </span>
  );
}

function ShapBadge({
  driver,
}: {
  driver: ChurnOutlookCustomer["top_shap_driver"];
}) {
  if (!driver) return <span className="text-xs text-muted-foreground">â€”</span>;
  const isUp = driver.direction === "increases_churn";
  const Icon = isUp ? TrendingUp : driver.shap_impact === 0 ? Minus : TrendingDown;
  const color = isUp ? "text-rose-400" : "text-emerald-400";
  const label = driver.feature.replace(/_/g, " ");
  return (
    <span className={`inline-flex items-center gap-1 text-xs font-medium ${color}`}>
      <Icon className="h-3 w-3 flex-shrink-0" />
      {label}
    </span>
  );
}

// --------------------------------------------------------------------------- //
// Main component                                                       //
// --------------------------------------------------------------------------- //

interface ChurnOutlookCustomersProps {
  refreshKey: number;
}

export default function ChurnOutlookCustomers({ refreshKey }: ChurnOutlookCustomersProps) {
  const { operatorId } = useOperatorContext();
  const { data, loading, error, execute } = useApi<ChurnOutlookCustomer[]>();

  const load = useCallback(() => {
    execute(`/api/churn/outlook/customers?operator_id=${operatorId}&limit=100`);
  }, [operatorId, execute]);

  useEffect(() => { load(); }, [load, refreshKey]);

  const rows = data ?? [];

  return (
    <Card className="glass border-white/10">
      <CardHeader className="pb-3">
        <div className="flex items-center justify-between flex-wrap gap-2">
          <CardTitle className="text-sm font-semibold flex items-center gap-2">
            <Users className="h-4 w-4 text-orange-400" />
            High-Risk Customers
            {!loading && rows.length > 0 && (
              <span className="text-xs font-normal text-muted-foreground">
                â€” {rows.length} subscriber{rows.length !== 1 ? "s" : ""} at elevated risk
              </span>
            )}
          </CardTitle>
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
      </CardHeader>

      <CardContent>
        {/* â”€â”€ Error â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€ */}
        {error && !loading && (
          <div className="flex items-center gap-2 text-xs text-amber-400 bg-amber-500/10 border border-amber-500/20 rounded-lg px-3 py-2 mb-3">
            <AlertTriangle className="h-3.5 w-3.5 flex-shrink-0" />
            {error}
          </div>
        )}

        {/* â”€â”€ Loading skeleton â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€ */}
        {loading && (
          <div className="space-y-2">
            {Array.from({ length: 6 }).map((_, i) => (
              <Skeleton key={i} className="h-10 w-full rounded-lg" />
            ))}
          </div>
        )}

        {/* â”€â”€ Empty state â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€ */}
        {!loading && !error && rows.length === 0 && (
          <div className="flex flex-col items-center justify-center py-10 gap-2 text-muted-foreground">
            <Users className="h-8 w-8 opacity-30" />
            <p className="text-sm">No high-risk subscribers found.</p>
            <p className="text-xs opacity-70">Run a churn scoring pass first.</p>
          </div>
        )}

        {/* â”€â”€ Table â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€ */}
        {!loading && rows.length > 0 && (
          <div className="overflow-x-auto -mx-1">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b border-white/10">
                  {["Subscriber", "Churn Probability", "Risk Tier", "Retention Action", "Top Driver"].map(h => (
                    <th
                      key={h}
                      className="text-left text-muted-foreground font-medium pb-2 px-2 whitespace-nowrap"
                    >
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((row, idx) => (
                  <tr
                    key={row.subscriber_id}
                    className={`border-b border-white/5 transition-colors hover:bg-white/5 ${
                      idx % 2 === 0 ? "" : "bg-white/[0.02]"
                    }`}
                  >
                    {/* Subscriber ID */}
                    <td className="py-2.5 px-2 font-mono font-medium text-foreground whitespace-nowrap">
                      {row.subscriber_id}
                    </td>

                    {/* Probability bar */}
                    <td className="py-2.5 px-2">
                      <ProbBar value={row.churn_probability} />
                    </td>

                    {/* Risk tier badge */}
                    <td className="py-2.5 px-2 whitespace-nowrap">
                      <span className={`inline-flex items-center px-2 py-0.5 rounded-full border text-xs font-medium capitalize ${RISK_TIER_BG[row.risk_tier] ?? ""}`}>
                        {row.risk_tier}
                      </span>
                    </td>

                    {/* Retention action */}
                    <td className="py-2.5 px-2 whitespace-nowrap">
                      <RetentionChip action={row.retention_action} />
                    </td>

                    {/* Top SHAP driver */}
                    <td className="py-2.5 px-2 whitespace-nowrap">
                      <ShapBadge driver={row.top_shap_driver} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
