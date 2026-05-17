"use client";

import React from "react";
import { Zap, Clock, Flame, Shield, Orbit, Info, X } from "lucide-react";
import type { RecommendedAction } from "@/lib/command-center-types";
import { API_URL } from "@/lib/utils";

/* ── Tier definitions ─────────────────────────────────────── */
const TIER_ORDER = ["immediate", "preventive", "long_term"] as const;
type Tier = (typeof TIER_ORDER)[number];

const TIER_META: Record<Tier, {
  title: string;
  sub: string;
  Icon: typeof Flame;
  color: string;
  border: string;
  activeBg: string;
  ring: string;
  badge: string;
}> = {
  immediate: {
    title: "Immediate",
    sub: "Execute now — containment & service restoration",
    Icon: Flame,
    color: "text-red-400",
    border: "border-red-500/30",
    activeBg: "bg-red-500/15",
    ring: "#f87171",
    badge: "bg-red-500/15 text-red-400 border-red-500/30",
  },
  preventive: {
    title: "Preventive",
    sub: "Stabilize trajectory before peak load",
    Icon: Shield,
    color: "text-amber-400",
    border: "border-amber-500/30",
    activeBg: "bg-amber-500/15",
    ring: "#fbbf24",
    badge: "bg-amber-500/15 text-amber-400 border-amber-500/30",
  },
  long_term: {
    title: "Long-term",
    sub: "Capacity, policy & structural improvements",
    Icon: Orbit,
    color: "text-teal-400",
    border: "border-teal-500/30",
    activeBg: "bg-teal-500/15",
    ring: "#2dd4bf",
    badge: "bg-teal-500/15 text-teal-400 border-teal-500/30",
  },
};

const PRIORITY_COLOR: Record<string, string> = {
  critical: "bg-red-500/15 text-red-400 border-red-500/30",
  high:     "bg-orange-500/15 text-orange-400 border-orange-500/30",
  medium:   "bg-amber-500/15 text-amber-400 border-amber-500/30",
  low:      "bg-emerald-500/15 text-emerald-400 border-emerald-500/30",
};

/* ── Confidence ring (SVG) ───────────────────────────────── */
function ConfRing({ value, color }: { value: number; color: string }) {
  const R = 18, cx = 22, cy = 22;
  const circ = 2 * Math.PI * R;
  const dash = circ * Math.min(1, Math.max(0, value));
  const gap = circ - dash;
  return (
    <svg viewBox="0 0 44 44" width={44} height={44} className="shrink-0" aria-hidden="true">
      <circle cx={cx} cy={cy} r={R} fill="none" stroke="rgba(255,255,255,0.07)" strokeWidth={4} />
      <circle
        cx={cx} cy={cy} r={R}
        fill="none" stroke={color} strokeWidth={4}
        strokeLinecap="round"
        strokeDasharray={`${dash.toFixed(2)} ${gap.toFixed(2)}`}
        transform={`rotate(-90 ${cx} ${cy})`}
      />
      <text x={cx} y={cy + 3.5} textAnchor="middle" fontSize="8" fontWeight="700"
        fill={color} fontFamily="monospace">
        {Math.round(value * 100)}%
      </text>
    </svg>
  );
}

/* ── Infer tier ──────────────────────────────────────────── */
function inferTier(a: RecommendedAction): Tier {
  if (a.strategy_tier) return a.strategy_tier as Tier;
  const w = (a.deploy_window || "").toLowerCase();
  const p = (a.priority || "").toLowerCase();
  if (p === "critical" || w.includes("immediate") || w.includes("0–15") || w.includes("0-15"))
    return "immediate";
  if (w.includes("maintenance window") || w.includes("planning cycle") || w.includes("24–72"))
    return "long_term";
  return "preventive";
}

/* ── Short title (first 4 words) ─────────────────────────── */
function shortTitle(title: string): string {
  const words = title.trim().split(/\s+/);
  if (words.length <= 4) return title;
  return words.slice(0, 4).join(" ") + "…";
}

/* ── Action card ─────────────────────────────────────────── */
function ActionCard({
  action,
  tierMeta,
  executiveMode,
  isImmediate,
}: {
  action: RecommendedAction;
  tierMeta: typeof TIER_META[Tier];
  executiveMode: boolean;
  isImmediate: boolean;
}) {
  const [expanded, setExpanded] = React.useState(false);
  const [execState, setExecState] = React.useState<"idle" | "loading" | "done" | "error">("idle");
  const priCls = PRIORITY_COLOR[action.priority?.toLowerCase() ?? ""] ?? PRIORITY_COLOR.medium;

  const handleExecute = async () => {
    setExecState("loading");
    try {
      const res = await fetch(`${API_URL}/api/command-center/execute-recommended`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action_type: action.id }),
      });
      setExecState(res.ok ? "done" : "error");
    } catch {
      setExecState("error");
    }
  };

  return (
    <div className="rounded-xl border border-border/35 bg-card/25 p-3 flex flex-col gap-2 hover:bg-card/40 transition-colors animate-fade-up">
      {/* Top: confidence ring + short title + i icon */}
      <div className="flex items-start gap-2">
        {action.confidence != null && !executiveMode && (
          <ConfRing value={action.confidence} color={tierMeta.ring} />
        )}
        <div className="flex-1 min-w-0">
          <div className="flex items-start justify-between gap-1">
            <h4 className="text-[13px] font-semibold text-foreground leading-snug">
              {shortTitle(action.title)}
            </h4>
            <button
              onClick={() => setExpanded((v) => !v)}
              className="shrink-0 mt-0.5 rounded-full p-0.5 text-muted-foreground hover:text-teal-400 hover:bg-teal-500/10 transition-colors"
              title={expanded ? "Hide details" : "Show full details"}
            >
              {expanded ? <X className="h-3.5 w-3.5" /> : <Info className="h-3.5 w-3.5" />}
            </button>
          </div>

          {/* badges */}
          <div className="flex flex-wrap items-center gap-1.5 mt-1">
            <span className={`inline-flex items-center rounded-md border px-1.5 py-0 text-[9px] font-bold uppercase ${priCls}`}>
              {action.priority}
            </span>
            {action.priority_tier && (
              <span className="text-[9px] font-mono text-violet-300/80">{action.priority_tier}</span>
            )}
          </div>
        </div>
      </div>

      {/* Expanded details (toggled by i icon) */}
      {expanded && (
        <div className="rounded-lg border border-border/30 bg-muted/10 px-2.5 py-2 space-y-1.5 animate-fade-up">
          <p className="text-[11px] font-semibold text-foreground/90">{action.title}</p>
          <p className="text-[11px] text-muted-foreground leading-relaxed">{action.rationale}</p>
          {executiveMode && action.confidence != null && (
            <p className="text-[9px] font-mono text-teal-400/80">
              Strategy confidence {(action.confidence * 100).toFixed(0)}%
            </p>
          )}
        </div>
      )}

      {/* Deploy window chip */}
      <div className="flex items-center gap-1.5 text-[10px] text-teal-400/90 font-medium mt-auto">
        <Clock className="h-3 w-3 shrink-0" />
        <span>{action.deploy_window}</span>
      </div>

      {/* Execute button — immediate tier only */}
      {isImmediate && (
        <button
          onClick={handleExecute}
          disabled={execState !== "idle"}
          className="mt-1 w-full rounded-lg border border-red-500/40 bg-red-500/15 text-red-300 text-[10px] font-bold py-1.5 transition-colors hover:bg-red-500/25 disabled:opacity-50"
        >
          {execState === "loading"
            ? "Executing…"
            : execState === "done"
            ? "Executed ✓"
            : execState === "error"
            ? "Failed — retry"
            : "Execute Now"}
        </button>
      )}
    </div>
  );
}

/* ── Main component ──────────────────────────────────────── */
export default function AIRecommendedActions({
  actions,
  executiveMode = false,
}: {
  actions: RecommendedAction[];
  executiveMode?: boolean;
}) {
  const source = executiveMode
    ? (() => {
        const imm  = actions.filter((a) => inferTier(a) === "immediate");
        const prev = actions.filter((a) => inferTier(a) === "preventive").slice(0, 3);
        const merged = [...imm, ...prev];
        return merged.length > 0 ? merged.slice(0, 6) : actions.slice(0, 5);
      })()
    : actions;

  // Group by tier
  const grouped = TIER_ORDER.map((tier) => ({
    tier,
    items: source.filter((a) => inferTier(a) === tier),
    meta: TIER_META[tier],
  })).filter((g) => g.items.length > 0);

  const flat = grouped.length > 0
    ? grouped
    : [{ tier: "preventive" as Tier, items: source, meta: TIER_META.preventive }];

  // Default to first available tier
  const [activeTier, setActiveTier] = React.useState<Tier>(() => flat[0]?.tier ?? "immediate");

  // When source changes (e.g. data refresh) ensure active tier is still valid
  const validTiers = flat.map((g) => g.tier);
  const effectiveActive = validTiers.includes(activeTier) ? activeTier : flat[0]?.tier ?? "immediate";

  const activeGroup = flat.find((g) => g.tier === effectiveActive) ?? flat[0];

  return (
    <section className="glass rounded-xl border border-border/50 overflow-hidden">
      {/* Header */}
      <div className="flex items-center gap-2 border-b border-border/40 px-4 py-3 bg-card/40">
        <Zap className="h-4 w-4 text-violet-400" />
        <div>
          <h2 className="text-sm font-semibold">Autonomous recovery strategies</h2>
          <p className="text-[10px] text-muted-foreground">
            {executiveMode
              ? "Executive priority — immediate & near-term mitigations"
              : "AI-ranked · tap a tier to explore"}
          </p>
        </div>
      </div>

      {/* Tier tab bar */}
      <div className="flex gap-1 px-3 pt-3 pb-0">
        {flat.map(({ tier, items, meta }) => {
          const isActive = tier === effectiveActive;
          const Icon = meta.Icon;
          return (
            <button
              key={tier}
              onClick={() => setActiveTier(tier)}
              className={`flex items-center gap-1.5 rounded-lg border px-3 py-2 text-[11px] font-bold uppercase tracking-wide transition-all duration-200 ${
                isActive
                  ? `${meta.border} ${meta.activeBg} ${meta.color}`
                  : "border-border/30 bg-card/10 text-muted-foreground hover:text-foreground hover:bg-card/25"
              }`}
            >
              <Icon className="h-3 w-3" />
              {meta.title}
              <span className={`rounded-full border px-1.5 py-0 text-[9px] ml-0.5 ${isActive ? meta.badge : "border-border/30 text-muted-foreground"}`}>
                {items.length}
              </span>
            </button>
          );
        })}
      </div>

      {/* Active tier sub-label */}
      {activeGroup && (
        <p className="px-4 pt-2 pb-0 text-[10px] text-muted-foreground">{activeGroup.meta.sub}</p>
      )}

      {/* Cards for active tier */}
      <div className="p-3 grid gap-2.5 grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 max-h-[520px] overflow-y-auto">
        {activeGroup?.items.length === 0 ? (
          <p className="text-[11px] text-muted-foreground text-center py-8 col-span-3">
            No actions in this tier.
          </p>
        ) : (
          activeGroup?.items.map((a) => (
            <ActionCard
              key={a.id}
              action={a}
              tierMeta={activeGroup.meta}
              executiveMode={executiveMode ?? false}
              isImmediate={effectiveActive === "immediate"}
            />
          ))
        )}
      </div>
    </section>
  );
}
