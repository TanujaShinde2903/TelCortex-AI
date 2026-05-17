"use client";

import { useEffect, useState } from "react";
import { Eye, EyeOff, Loader2, MapPin, Phone, Radio, Hash } from "lucide-react";
import { useApi } from "@/hooks/useApi";

/* ── Types ───────────────────────────────────────────────── */
interface AlertItem {
  id: number;
  agent_type: string;
  severity: string;
  title: string;
  description: string;
  cdr_id: number | null;
  metadata: Record<string, unknown> | null;
  is_resolved: boolean;
  batch_id: string | null;
  correlation_id: string | null;
  created_at: string | null;
}

interface AlertList {
  items: AlertItem[];
  total: number;
}

/* ── Severity styling ────────────────────────────────────── */
const SEV: Record<string, { dot: string; pill: string; text: string }> = {
  critical: { dot: "bg-red-500",     pill: "bg-red-500/15    border-red-500/35    text-red-400",     text: "text-red-400"     },
  high:     { dot: "bg-orange-500",  pill: "bg-orange-500/15 border-orange-500/35 text-orange-400",  text: "text-orange-400"  },
  medium:   { dot: "bg-amber-500",   pill: "bg-amber-500/15  border-amber-500/35  text-amber-400",   text: "text-amber-400"   },
  low:      { dot: "bg-emerald-500", pill: "bg-emerald-500/15 border-emerald-500/35 text-emerald-400", text: "text-emerald-400" },
};

function sevStyle(s: string) {
  return SEV[s.toLowerCase()] ?? SEV.medium;
}

/* ── Time ago ────────────────────────────────────────────── */
function timeAgo(iso: string | null): string {
  if (!iso) return "—";
  const t = new Date(iso.replace(/Z$/, "")).getTime();
  if (Number.isNaN(t)) return "—";
  const diff = (Date.now() - t) / 1000;
  if (diff < 60) return `${Math.max(1, Math.round(diff))}s ago`;
  if (diff < 3600) return `${Math.round(diff / 60)}m ago`;
  if (diff < 86400) return `${Math.round(diff / 3600)}h ago`;
  return `${Math.round(diff / 86400)}d ago`;
}

/* ── Pick a "where" locator from metadata ────────────────── */
type Locator = { Icon: typeof MapPin; label: string };

function getLocator(alert: AlertItem): Locator {
  const m = alert.metadata ?? {};
  const tower = (m as Record<string, unknown>).tower_id;
  const caller = (m as Record<string, unknown>).caller_number;
  const callee = (m as Record<string, unknown>).callee_number;
  const zone = (m as Record<string, unknown>).zone ?? (m as Record<string, unknown>).location;

  if (typeof tower === "string" && tower)
    return { Icon: Radio, label: tower };
  if (typeof zone === "string" && zone)
    return { Icon: MapPin, label: zone };
  if (typeof caller === "string" && caller)
    return { Icon: Phone, label: maskPhone(caller) };
  if (typeof callee === "string" && callee)
    return { Icon: Phone, label: maskPhone(callee) };
  return { Icon: Hash, label: `Alert #${alert.id}` };
}

function maskPhone(p: string): string {
  if (p.length < 6) return p;
  const head = p.slice(0, 4);
  const tail = p.slice(-4);
  return `${head}***${tail}`;
}

/* ── Single finding row ──────────────────────────────────── */
function FindingRow({ alert }: { alert: AlertItem }) {
  const [expanded, setExpanded] = useState(false);
  const sev = sevStyle(alert.severity);
  const loc = getLocator(alert);
  const LocIcon = loc.Icon;

  return (
    <div className="rounded-lg border border-border/35 bg-card/15 transition-colors hover:bg-card/30">
      {/* Compact row */}
      <div className="flex items-center gap-2 px-2.5 py-1.5 text-[11px]">
        {/* Severity dot */}
        <span className={`h-2 w-2 rounded-full shrink-0 ${sev.dot} ${alert.severity.toLowerCase() === "critical" ? "animate-pulse" : ""}`} />
        {/* Severity pill */}
        <span className={`hidden sm:inline-flex items-center rounded border px-1.5 py-0 text-[8px] font-bold uppercase ${sev.pill}`}>
          {alert.severity}
        </span>
        {/* Locator */}
        <span className="flex items-center gap-1 text-foreground/90 truncate flex-1 min-w-0">
          <LocIcon className="h-3 w-3 text-muted-foreground shrink-0" />
          <span className="truncate">{loc.label}</span>
        </span>
        {/* Time */}
        <span className="text-muted-foreground text-[10px] shrink-0">{timeAgo(alert.created_at)}</span>
        {/* Eye button */}
        <button
          onClick={(e) => {
            e.stopPropagation();
            setExpanded((v) => !v);
          }}
          className={`shrink-0 rounded p-1 transition-colors ${
            expanded ? "text-teal-400 bg-teal-500/10" : "text-muted-foreground hover:text-teal-400 hover:bg-teal-500/10"
          }`}
          title={expanded ? "Hide details" : "View details"}
        >
          {expanded ? <EyeOff className="h-3 w-3" /> : <Eye className="h-3 w-3" />}
        </button>
      </div>

      {/* Inline detail */}
      {expanded && (
        <div className="border-t border-border/30 px-3 py-2 space-y-2 text-[10px] animate-fade-up">
          <div>
            <p className="text-[9px] font-bold uppercase text-muted-foreground tracking-wide mb-0.5">{alert.title}</p>
            <p className="text-[11px] text-foreground/90 leading-snug">{alert.description}</p>
          </div>
          <div className="flex flex-wrap gap-1.5 text-muted-foreground">
            <span className={`inline-flex items-center rounded border px-1.5 py-0.5 font-mono ${sev.pill}`}>
              {alert.severity.toUpperCase()}
            </span>
            <span className="inline-flex items-center rounded border border-border/40 bg-muted/20 px-1.5 py-0.5 font-mono">
              Alert #{alert.id}
            </span>
            {alert.cdr_id != null && (
              <span className="inline-flex items-center rounded border border-cyan-500/25 bg-cyan-500/8 px-1.5 py-0.5 font-mono text-cyan-300/90">
                CDR #{alert.cdr_id}
              </span>
            )}
            {alert.batch_id && (
              <span className="inline-flex items-center rounded border border-border/40 bg-muted/15 px-1.5 py-0.5 font-mono">
                batch {alert.batch_id.slice(0, 8)}
              </span>
            )}
          </div>
          {alert.metadata && Object.keys(alert.metadata).length > 0 && (
            <div className="rounded-md border border-border/30 bg-muted/10 px-2 py-1.5">
              <p className="text-[8px] font-bold uppercase text-muted-foreground/80 mb-1">metadata</p>
              <div className="grid grid-cols-2 gap-x-3 gap-y-0.5">
                {Object.entries(alert.metadata).slice(0, 8).map(([k, v]) => (
                  <div key={k} className="flex justify-between gap-2 text-[9px]">
                    <span className="text-muted-foreground truncate">{k}</span>
                    <span className="text-foreground/85 font-mono truncate">{String(v).slice(0, 28)}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

/* ── Main component ──────────────────────────────────────── */
export default function AgentFindings({
  agentType,
  active,
}: {
  agentType: string;
  active: boolean;
}) {
  const { data, loading, error, execute } = useApi<AlertList>();

  useEffect(() => {
    if (active) {
      execute(`/api/alerts/?agent_type=${agentType}&resolved=false&per_page=5`);
    }
  }, [active, agentType, execute]);

  if (!active) return null;

  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between">
        <p className="text-[9px] font-bold uppercase tracking-wider text-muted-foreground">Recent findings</p>
        {data && data.total > 0 && (
          <span className="text-[9px] text-muted-foreground">{data.items.length} of {data.total}</span>
        )}
      </div>

      {loading && (
        <div className="flex items-center justify-center py-3 text-muted-foreground gap-2">
          <Loader2 className="h-3 w-3 animate-spin" />
          <span className="text-[10px]">Loading findings…</span>
        </div>
      )}
      {error && (
        <p className="text-[10px] text-red-400 py-2">Failed to load findings: {error}</p>
      )}
      {!loading && !error && data && data.items.length === 0 && (
        <p className="text-[10px] text-muted-foreground py-2 text-center">No active findings — agent is clear.</p>
      )}
      {!loading && !error && data && data.items.length > 0 && (
        <div className="space-y-1">
          {data.items.map((a) => (
            <FindingRow key={a.id} alert={a} />
          ))}
        </div>
      )}
    </div>
  );
}

/* ── Hook for the count summary on collapsed cards ───────── */
export function useFindingsSummary(agentType: string, refreshKey: number) {
  const [counts, setCounts] = useState<{ active: number; critical: number } | null>(null);

  useEffect(() => {
    let cancelled = false;
    import("@/lib/utils").then(({ apiFetch }) => {
      apiFetch<AlertList>(`/api/alerts/?agent_type=${agentType}&resolved=false&per_page=100`)
        .then((res) => {
          if (cancelled) return;
          const items = res.data?.items ?? [];
          setCounts({
            active: res.data?.total ?? items.length,
            critical: items.filter((a) => a.severity.toLowerCase() === "critical").length,
          });
        })
        .catch(() => {
          if (!cancelled) setCounts({ active: 0, critical: 0 });
        });
    });
    return () => {
      cancelled = true;
    };
  }, [agentType, refreshKey]);

  return counts;
}
