"use client";

import { useState, useCallback, useEffect } from "react";
import {
  UserMinus, ChevronDown, ChevronUp, TrendingUp, TrendingDown,
  Minus, AlertCircle, Loader2, RefreshCw, SlidersHorizontal,
  Headphones, Wifi, Tag, Gift, ArrowUpCircle, Eye,
  PhoneCall,
} from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { useApi } from "@/hooks/useApi";
import { useOperatorContext } from "@/contexts/OperatorContext";
import { apiFetch } from "@/lib/utils";
import type {
  SubscriberChurnScore,
  ChurnSubscribersResponse,
  SubscriberChurnDetail,
  ShapDriver,
} from "@/lib/churn-types";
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
    <div className="flex items-center gap-2 w-full">
      <div className="flex-1 h-1.5 rounded-full bg-white/10 overflow-hidden">
        <div className={`h-full rounded-full transition-all duration-500 ${color}`} style={{ width: `${pct}%` }} />
      </div>
      <span className="text-xs tabular-nums w-9 text-right font-medium">{pct}%</span>
    </div>
  );
}

const RETENTION_CONFIG: Record<string, { label: string; icon: React.ElementType; style: string }> = {
  priority_support:    { label: "Priority Support",    icon: Headphones,    style: "bg-blue-500/15 text-blue-400 border-blue-500/30"     },
  network_improvement: { label: "Network Upgrade",     icon: Wifi,          style: "bg-amber-500/15 text-amber-400 border-amber-500/30"   },
  offer_discount:      { label: "Offer Discount",      icon: Tag,           style: "bg-emerald-500/15 text-emerald-400 border-emerald-500/30" },
  loyalty_bonus:       { label: "Loyalty Bonus",       icon: Gift,          style: "bg-violet-500/15 text-violet-400 border-violet-500/30" },
  plan_upgrade:        { label: "Plan Upgrade",        icon: ArrowUpCircle, style: "bg-teal-500/15 text-teal-400 border-teal-500/30"      },
  proactive_outreach:  { label: "Proactive Outreach",  icon: PhoneCall,     style: "bg-pink-500/15 text-pink-400 border-pink-500/30"      },
  monitor:             { label: "Monitor",             icon: Eye,           style: "bg-white/5 text-muted-foreground border-white/10"     },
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

// --------------------------------------------------------------------------- //

function RetentionSummary({ items }: { items: SubscriberChurnScore[] }) {
  const counts: Record<string, number> = {};
  for (const s of items) {
    const key = s.retention_action ?? "monitor";
    counts[key] = (counts[key] ?? 0) + 1;
  }
  const sorted = Object.entries(counts).sort((a, b) => b[1] - a[1]).slice(0, 4);
  if (sorted.length === 0) return null;
  return (
    <div className="flex flex-wrap gap-2 px-4 py-2 border-b border-white/5">
      {sorted.map(([action, count]) => {
        const cfg = RETENTION_CONFIG[action] ?? RETENTION_CONFIG.monitor;
        const Icon = cfg.icon;
        return (
          <span key={action} className={`inline-flex items-center gap-1 text-[10px] px-2 py-0.5 rounded-full border ${cfg.style}`}>
            <Icon className="h-2.5 w-2.5" />
            {cfg.label}: <strong>{count}</strong>
          </span>
        );
      })}
    </div>
  );
}

// --------------------------------------------------------------------------- //

function ShapImpactRow({ driver, maxAbs }: { driver: ShapDriver; maxAbs: number }) {
  const positive = driver.direction === "increases_churn";
  const Icon = positive ? TrendingUp : (driver.shap_impact === 0 ? Minus : TrendingDown);
  const color = positive ? "text-red-400" : "text-emerald-400";
  const barWidth = maxAbs > 0 ? Math.min(100, (Math.abs(driver.shap_impact) / maxAbs) * 100) : 0;
  const barColor = positive ? "bg-red-400/60" : "bg-emerald-400/60";

  return (
    <div className="flex items-center gap-2 text-xs group">
      <Icon className={`h-3 w-3 flex-shrink-0 ${color}`} />
      <span className="w-36 truncate text-foreground/85 group-hover:text-foreground transition-colors" title={driver.feature}>
        {driver.feature.replace(/_/g, " ")}
      </span>
      <span className="w-14 text-right tabular-nums text-muted-foreground text-[10px]">
        {typeof driver.value === "number" ? driver.value.toFixed(2) : driver.value}
      </span>
      <div className="flex-1 h-1.5 rounded bg-white/5 overflow-hidden">
        <div className={`h-full rounded transition-all duration-300 ${barColor}`} style={{ width: `${barWidth}%` }} />
      </div>
      <span className={`w-14 text-right tabular-nums text-[10px] font-medium ${color}`}>
        {driver.shap_impact >= 0 ? "+" : ""}{driver.shap_impact.toFixed(3)}
      </span>
    </div>
  );
}

// --------------------------------------------------------------------------- //

function ExpandedExplanation({
  subscriber, operatorId,
}: {
  subscriber: SubscriberChurnScore; operatorId: string;
}) {
  const [detail, setDetail] = useState<SubscriberChurnDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [fetched, setFetched] = useState(false);

  const loadDetail = useCallback(async () => {
    if (fetched) return;
    setLoading(true);
    try {
      const res = await apiFetch<{ status: string; data: SubscriberChurnDetail }>(
        `/api/churn/subscribers/${subscriber.subscriber_id}/explain?operator_id=${operatorId}`
      );
      if (res.data) setDetail(res.data);
    } catch { /* fallback to inline SHAP */ }
    finally { setLoading(false); setFetched(true); }
  }, [subscriber.subscriber_id, operatorId, fetched]);

  if (!fetched && !loading) loadDetail();

  const drivers =
    detail?.full_shap_drivers?.length ? detail.full_shap_drivers : subscriber.shap_top_drivers;
  const maxAbs = drivers.reduce((m, d) => Math.max(m, Math.abs(d.shap_impact)), 0);

  return (
    <div className="mx-4 mb-3 rounded-xl border border-white/8 bg-white/3 p-3 space-y-3">
      {/* Retention recommendation header */}
      {subscriber.retention_action && subscriber.retention_action !== "monitor" && (
        <div className="flex items-center gap-2 pb-2 border-b border-white/8">
          <span className="text-[10px] text-muted-foreground font-medium uppercase tracking-wide">Recommended Action</span>
          <RetentionChip action={subscriber.retention_action} />
        </div>
      )}

      {/* SHAP drivers */}
      <div>
        <p className="text-xs font-medium text-muted-foreground mb-2 flex items-center gap-1.5">
          SHAP Feature Contributions
          {loading && <Loader2 className="h-3 w-3 animate-spin" />}
            <span className="text-muted-foreground/50 font-normal ml-auto">
              {"\u2191"} increases churn &middot; {"\u2193"} decreases
            </span>
        </p>
        {drivers.length === 0 ? (
          <p className="text-xs text-muted-foreground italic">
            No SHAP data available -  train a model first.
          </p>
        ) : (
          <div className="space-y-2">
            <div className="grid grid-cols-[12px_1fr_56px_1fr_56px] gap-2 text-[10px] text-muted-foreground border-b border-white/5 pb-1">
              <span />
              <span>Feature</span>
              <span className="text-right">Value</span>
              <span>Impact</span>
              <span className="text-right">SHAP</span>
            </div>
            {drivers.map((d, i) => <ShapImpactRow key={i} driver={d} maxAbs={maxAbs} />)}
          </div>
        )}
      </div>

      {/* Scored at */}
      {subscriber.scored_at && (
        <p className="text-[10px] text-muted-foreground border-t border-white/5 pt-2">
          Scored {new Date(subscriber.scored_at).toLocaleString()}
          {subscriber.model_version && <> · model <span className="font-mono">{subscriber.model_version}</span></>}
        </p>
      )}
    </div>
  );
}

// --------------------------------------------------------------------------- //
// Main component                                                      //
// --------------------------------------------------------------------------- //

interface ChurnRiskTableProps { refreshKey?: number }

export default function ChurnRiskTable({ refreshKey }: ChurnRiskTableProps) {
  const { operatorId } = useOperatorContext();
  const [threshold, setThreshold] = useState(0.6);
  const [page, setPage] = useState(1);
  const [expandedId, setExpandedId] = useState<number | null>(null);

  const { data, loading, error, execute } = useApi<ChurnSubscribersResponse>();

  const load = useCallback(
    (thresh = threshold, p = page) => {
      execute(`/api/churn/subscribers?operator_id=${operatorId}&threshold=${thresh}&page=${p}&per_page=50`);
    },
    [operatorId, threshold, page, execute]
  );

  // Proper useEffect for initial load + refreshKey
  useEffect(() => { load(); }, [load, refreshKey]); // eslint-disable-line react-hooks/exhaustive-deps

  const result = data;
  const items: SubscriberChurnScore[] = result?.items ?? [];

  const onThresholdChange = (v: number) => {
    setThreshold(v);
    setPage(1);
    load(v, 1);
  };

  const toggleRow = (id: number) => setExpandedId(prev => prev === id ? null : id);

  return (
    <Card className="glass border-white/10">
      <CardHeader className="pb-3">
        <div className="flex items-center justify-between gap-3 flex-wrap">
          <CardTitle className="text-sm flex items-center gap-2">
            <UserMinus className="h-4 w-4 text-rose-400" />
            High-Risk Subscribers
            {result && (
              <Badge className="ml-1 bg-rose-500/20 text-rose-400 border-rose-500/30 text-xs">
                {result.total} at risk
              </Badge>
            )}
          </CardTitle>

          <div className="flex items-center gap-3">
            <div className="flex items-center gap-2">
              <SlidersHorizontal className="h-3.5 w-3.5 text-muted-foreground" />
              <span className="text-xs text-muted-foreground">Min risk:</span>
              <input
                type="range" min={0.4} max={0.9} step={0.05} value={threshold}
                onChange={e => onThresholdChange(parseFloat(e.target.value))}
                className="w-24 accent-rose-400 cursor-pointer"
              />
              <span className="text-xs font-mono text-rose-400 w-10">
                {Math.round(threshold * 100)}%
              </span>
            </div>
            <button onClick={() => load()} className="p-1.5 rounded-lg hover:bg-white/10 transition-colors" title="Refresh">
              <RefreshCw className={`h-3.5 w-3.5 text-muted-foreground ${loading ? "animate-spin" : ""}`} />
            </button>
          </div>
        </div>
      </CardHeader>

      <CardContent className="p-0">
        {error && (
          <div className="flex items-center gap-2 text-xs text-red-400 px-4 pb-3">
            <AlertCircle className="h-4 w-4" /> {error}
          </div>
        )}

        {/* Retention action summary */}
        {items.length > 0 && <RetentionSummary items={items} />}

        {loading && items.length === 0 ? (
          <div className="space-y-2 px-4 pb-4">
            {[...Array(5)].map((_, i) => <Skeleton key={i} className="h-10 rounded-lg" />)}
          </div>
        ) : items.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-12 text-muted-foreground gap-2">
            <UserMinus className="h-8 w-8 opacity-30" />
            <p className="text-sm">
              {result
                ? `No subscribers above ${Math.round(threshold * 100)}% risk threshold`
                : "Train a model to see churn predictions"}
            </p>
            <p className="text-xs opacity-60">POST /api/churn/retrain to generate scores</p>
          </div>
        ) : (
          <>
            {/* Table header */}
            <div className="grid grid-cols-[2fr_1.5fr_1fr_1.5fr_auto] gap-3 px-4 py-2 text-xs text-muted-foreground border-b border-white/5">
              <span>Subscriber</span>
              <span>Churn Risk</span>
              <span>Tier</span>
              <span>Action</span>
              <span className="w-5" />
            </div>

            {/* Rows */}
            <div className="divide-y divide-white/5">
              {items.map(item => {
                const isExpanded = expandedId === item.id;
                return (
                  <div key={item.id}>
                    <div
                      className="grid grid-cols-[2fr_1.5fr_1fr_1.5fr_auto] gap-3 items-center px-4 py-2.5 hover:bg-white/5 transition-colors cursor-pointer"
                      onClick={() => toggleRow(item.id)}
                    >
                      <span className="text-xs font-mono text-foreground truncate">
                        {item.subscriber_id}
                      </span>
                      <ProbBar value={item.churn_probability} />
                      <span className={`text-xs px-2 py-0.5 rounded-full border font-medium w-fit ${RISK_TIER_BG[item.risk_tier] ?? ""}`}>
                        {item.risk_tier}
                      </span>
                      <RetentionChip action={item.retention_action} />
                      <div className="w-5 flex justify-end">
                        {isExpanded
                          ? <ChevronUp className="h-3.5 w-3.5 text-muted-foreground" />
                          : <ChevronDown className="h-3.5 w-3.5 text-muted-foreground" />
                        }
                      </div>
                    </div>

                    {isExpanded && (
                      <ExpandedExplanation subscriber={item} operatorId={operatorId} />
                    )}
                  </div>
                );
              })}
            </div>

            {/* Pagination */}
            {result && result.pages > 1 && (
              <div className="flex items-center justify-between px-4 py-3 border-t border-white/5">
                <span className="text-xs text-muted-foreground">
                  Page {result.page} of {result.pages} · {result.total} subscribers
                </span>
                <div className="flex gap-2">
                  <button
                    disabled={page <= 1}
                    onClick={() => { const p = page - 1; setPage(p); load(threshold, p); }}
                    className="px-3 py-1 text-xs rounded-lg border border-white/10 hover:bg-white/10 disabled:opacity-30 disabled:cursor-not-allowed transition-colors"
                  >
                    Previous
                  </button>
                  <button
                    disabled={page >= result.pages}
                    onClick={() => { const p = page + 1; setPage(p); load(threshold, p); }}
                    className="px-3 py-1 text-xs rounded-lg border border-white/10 hover:bg-white/10 disabled:opacity-30 disabled:cursor-not-allowed transition-colors"
                  >
                    Next
                  </button>
                </div>
              </div>
            )}
          </>
        )}
      </CardContent>
    </Card>
  );
}
