"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  Heart,
  PauseCircle,
  Shield,
  Wifi,
  Wrench,
  Zap,
} from "lucide-react";
import { API_URL } from "@/lib/utils";

/* ── Action metadata ──────────────────────────────────────── */
const ACTION_ICONS: Record<string, React.ElementType> = {
  block_sim:            Shield,
  block_number:         Shield,
  reroute_traffic:      Wifi,
  schedule_maintenance: Wrench,
  hold_billing:         PauseCircle,
  offer_retention:      Heart,
  escalate_priority:    AlertTriangle,
};

const ACTION_DESCRIPTIONS: Record<string, string> = {
  block_sim:            "SIM blocked",
  block_number:         "Number blocked",
  reroute_traffic:      "Traffic rerouted",
  schedule_maintenance: "Maintenance dispatched",
  hold_billing:         "Billing held",
  offer_retention:      "Retention offer sent",
  escalate_priority:    "Priority escalated",
};

const ACTION_COLORS: Record<string, string> = {
  block_sim:            "text-red-400",
  block_number:         "text-red-400",
  reroute_traffic:      "text-cyan-400",
  schedule_maintenance: "text-amber-400",
  hold_billing:         "text-violet-400",
  offer_retention:      "text-emerald-400",
  escalate_priority:    "text-orange-400",
};

/* ── Time ago ─────────────────────────────────────────────── */
function timeAgo(iso: string | null | undefined): string {
  if (!iso) return "";
  const diff = Math.floor((Date.now() - new Date(iso).getTime()) / 1000);
  if (diff < 60) return `${diff}s ago`;
  if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
  return `${Math.floor(diff / 3600)}h ago`;
}

/* ── Action row ───────────────────────────────────────────── */
interface ActionItem {
  id?: number;
  action_type: string;
  executed_at?: string | null;
  alert_id?: number | null;
  params?: Record<string, unknown>;
  auto_approved?: boolean;
  _live?: boolean;
}

function ActionRow({ item }: { item: ActionItem }) {
  const Icon = ACTION_ICONS[item.action_type] ?? Zap;
  const color = ACTION_COLORS[item.action_type] ?? "text-teal-400";
  const label = ACTION_DESCRIPTIONS[item.action_type] ?? item.action_type.replace(/_/g, " ");

  // Extract a useful detail from params
  const detail = (() => {
    const p = item.params ?? {};
    if (p.msisdn) return `· ${p.msisdn}`;
    if (p.tower_id) return `· tower ${p.tower_id}`;
    if (p.subscriber_id) return `· sub ${p.subscriber_id}`;
    if (item.alert_id) return `· alert #${item.alert_id}`;
    return "";
  })();

  return (
    <div className={`flex items-center gap-2.5 py-1.5 ${item._live ? "animate-fade-up" : ""}`}>
      <div className={`h-5 w-5 shrink-0 flex items-center justify-center rounded-md bg-card/40 border border-border/30 ${color}`}>
        <Icon className="h-3 w-3" />
      </div>
      <span className={`text-[11px] font-semibold ${color}`}>{label}</span>
      {detail && (
        <span className="text-[10px] text-muted-foreground font-mono truncate max-w-[140px]">{detail}</span>
      )}
      <span className="ml-auto text-[9px] text-muted-foreground/60 shrink-0 tabular-nums">
        {timeAgo(item.executed_at)}
      </span>
    </div>
  );
}

/* ── Main component ───────────────────────────────────────── */
export default function LiveAutomationFeed() {
  const [items, setItems] = useState<ActionItem[]>([]);
  const [summary, setSummary] = useState<Record<string, number>>({});
  const [hours, setHours] = useState(1);
  const [loading, setLoading] = useState(true);

  const loadFeed = useCallback(async () => {
    try {
      const res = await fetch(`${API_URL}/api/actions/recent-auto?hours=${hours}&limit=8`);
      if (!res.ok) return;
      const json = await res.json();
      setItems((json.data?.actions ?? []).map((a: ActionItem) => ({ ...a, _live: false })));
      setSummary(json.data?.summary ?? {});
    } finally {
      setLoading(false);
    }
  }, [hours]);

  useEffect(() => {
    loadFeed();
  }, [loadFeed]);

  // Listen for real-time auto-actions via custom DOM event
  const itemsRef = useRef(items);
  itemsRef.current = items;

  useEffect(() => {
    const handler = (e: Event) => {
      const action = (e as CustomEvent<ActionItem>).detail;
      if (!action?.action_type) return;
      setItems((prev) => [{ ...action, _live: true, executed_at: action.executed_at ?? new Date().toISOString() }, ...prev].slice(0, 8));
      setSummary((prev) => ({
        ...prev,
        [action.action_type]: (prev[action.action_type] ?? 0) + 1,
      }));
    };
    window.addEventListener("TelCortex:auto_action", handler);
    return () => window.removeEventListener("TelCortex:auto_action", handler);
  }, []);

  const totalActions = Object.values(summary).reduce((a, b) => a + b, 0);

  // Build headline sentence
  const headlineParts = Object.entries(summary)
    .sort((a, b) => b[1] - a[1])
    .slice(0, 4)
    .map(([type, count]) => `${count} ${ACTION_DESCRIPTIONS[type] ?? type.replace(/_/g, " ")}`)
    .join(", ");

  if (loading) return null;
  if (totalActions === 0 && items.length === 0) {
    return (
      <div className="rounded-xl border border-border/35 bg-card/15 px-4 py-3">
        <div className="flex items-center gap-2 mb-1">
          <Zap className="h-3.5 w-3.5 text-teal-400" />
          <span className="text-[11px] font-bold text-foreground/80">Live Automation Feed</span>
          <span className="ml-auto text-[9px] text-muted-foreground/60">Last {hours}h</span>
        </div>
        <p className="text-[10px] text-muted-foreground">
          No auto-executed actions in the last {hours}h — system nominal or agents pending first CDR batch.
        </p>
      </div>
    );
  }

  return (
    <div className="rounded-xl border border-emerald-500/20 bg-emerald-500/5 overflow-hidden">
      {/* Header */}
      <div className="flex items-center gap-2 px-4 py-2.5 border-b border-emerald-500/15 bg-card/30">
        <span className="h-1.5 w-1.5 rounded-full bg-emerald-400 animate-pulse shrink-0" />
        <Zap className="h-3.5 w-3.5 text-emerald-400" />
        <span className="text-[11px] font-bold text-emerald-300">Live Automation Feed</span>
        <span className="ml-auto text-[9px] text-muted-foreground/60 shrink-0">
          Last {hours}h · 0 human actions required
        </span>
      </div>

      {/* Headline */}
      <div className="px-4 py-2 border-b border-border/20">
        <p className="text-[12px] font-semibold text-foreground/90">
          AI auto-acted{" "}
          <span className="text-emerald-400 tabular-nums font-bold">{totalActions}</span>{" "}
          time{totalActions !== 1 ? "s" : ""} in the last {hours}h
          {headlineParts && (
            <span className="text-[10px] font-normal text-muted-foreground ml-1">
              — {headlineParts}
            </span>
          )}
        </p>
      </div>

      {/* Action rows */}
      <div className="px-4 py-1 divide-y divide-border/15">
        {items.map((item, i) => (
          <ActionRow key={item.id ?? `live-${i}`} item={item} />
        ))}
      </div>

      {/* Footer: time range selector */}
      <div className="flex items-center gap-2 px-4 py-2 border-t border-border/20">
        <span className="text-[9px] text-muted-foreground">Show last:</span>
        {[1, 3, 6].map((h) => (
          <button
            key={h}
            onClick={() => setHours(h)}
            className={`text-[9px] font-bold rounded px-1.5 py-0.5 border transition-colors ${
              hours === h
                ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-400"
                : "border-border/30 text-muted-foreground hover:text-foreground"
            }`}
          >
            {h}h
          </button>
        ))}
      </div>
    </div>
  );
}
