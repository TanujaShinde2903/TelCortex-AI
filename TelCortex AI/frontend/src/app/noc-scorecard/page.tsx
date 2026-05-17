"use client";

import { useEffect, useState, useRef } from "react";
import Link from "next/link";
import {
  BarChart2,
  Signal,
  PhoneOff,
  Volume2,
  Wifi,
  AlertTriangle,
  DollarSign,
  Pause,
  Bot,
  CheckCircle2,
  Activity,
  RefreshCw,
  Info,
  X,
  Search,
  Radio,
  MapPin,
  Gauge,
  Users,
  TrendingDown,
  Loader2,
} from "lucide-react";
import { API_URL } from "@/lib/utils";

interface KPIValue {
  value: number;
  unit: string;
  grade: "green" | "amber" | "red";
  label: string;
  description: string;
  available_towers?: number;
  total_towers?: number;
}

interface NetworkHealth {
  total_voice_records: number;
  cssr: KPIValue;
  tch_drop_rate: KPIValue;
  mos: KPIValue;
  availability: KPIValue;
}

interface RevenueAssurance {
  revenue_alerts: number;
  billing_holds: number;
  revenue_at_risk_inr: number;
}

interface AIPerformance {
  cdrs_analyzed: number;
  auto_resolved: number;
  auto_resolved_pct: number;
  agent_precision_pct: number | null;
  total_resolved: number;
}

interface Scorecard {
  hours: number;
  computed_at: string;
  network_health: NetworkHealth;
  revenue_assurance: RevenueAssurance;
  ai_performance: AIPerformance;
}

const GRADE_COLORS: Record<string, { bg: string; border: string; text: string; dot: string }> = {
  green: { bg: "from-emerald-500/15 to-emerald-500/5", border: "border-emerald-500/30", text: "text-emerald-400", dot: "bg-emerald-400" },
  amber: { bg: "from-amber-500/15 to-amber-500/5", border: "border-amber-500/30", text: "text-amber-400", dot: "bg-amber-400" },
  red:   { bg: "from-red-500/15 to-red-500/5",     border: "border-red-500/30",     text: "text-red-400",     dot: "bg-red-400"     },
};

function formatINR(amount: number): string {
  if (amount >= 10_000_000) return `\u20b9${(amount / 10_000_000).toFixed(2)} Cr`;
  if (amount >= 100_000)    return `\u20b9${(amount / 100_000).toFixed(1)} L`;
  if (amount >= 1_000)      return `\u20b9${(amount / 1_000).toFixed(1)}k`;
  return `\u20b9${amount.toFixed(0)}`;
}

export default function NOCScorecardPage() {
  const [data, setData] = useState<Scorecard | null>(null);
  const [loading, setLoading] = useState(true);
  const [hours, setHours] = useState(24);
  const [refreshTick, setRefreshTick] = useState(0);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    fetch(`${API_URL}/api/metrics/noc-scorecard?hours=${hours}`)
      .then((r) => r.json())
      .then((json) => {
        if (!cancelled) {
          setData(json.data ?? null);
          setLoading(false);
        }
      })
      .catch(() => {
        if (!cancelled) setLoading(false);
      });
    return () => { cancelled = true; };
  }, [hours, refreshTick]);

  return (
    <div className="max-w-[1400px] mx-auto space-y-5">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-lg font-semibold text-foreground flex items-center gap-2">
            <BarChart2 className="h-5 w-5 text-teal-400" />
            NOC Performance Scorecard
          </h1>
          <p className="text-xs text-muted-foreground">
            Single-page management view of network health, revenue assurance, and AI performance.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <div className="flex items-center rounded-lg border border-border/40 bg-muted/20 p-0.5">
            {[1, 24, 168].map((h) => (
              <button
                key={h}
                onClick={() => setHours(h)}
                className={`px-2.5 py-1 text-[11px] rounded-md transition-colors ${
                  hours === h ? "bg-primary/20 text-primary font-semibold" : "text-muted-foreground hover:text-foreground"
                }`}
              >
                {h === 1 ? "1h" : h === 24 ? "24h" : "7d"}
              </button>
            ))}
          </div>
          <button
            onClick={() => setRefreshTick((t) => t + 1)}
            className="p-1.5 rounded-lg border border-border/40 bg-muted/20 text-muted-foreground hover:text-foreground transition-colors"
            title="Refresh"
          >
            <RefreshCw className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {loading && !data ? (
        <div className="space-y-3">
          {[1, 2, 3].map((i) => (
            <div key={i} className="rounded-xl border border-border/30 bg-card/20 p-4">
              <div className="h-32 animate-pulse bg-muted/20 rounded-lg" />
            </div>
          ))}
        </div>
      ) : data ? (
        <>
          {/* SECTION 1: Network Health */}
          <Section
            title="Network Health"
            icon={<Activity className="h-4 w-4 text-emerald-400" />}
            subtitle={`Industry-standard KPIs · ${data.network_health.total_voice_records.toLocaleString()} voice records`}
          >
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
              <KPITile
                icon={<Signal className="h-4 w-4" />}
                kpi={data.network_health.cssr}
                format={(v) => `${v.toFixed(2)}`}
                info="Call Setup Success Rate — percentage of call attempts that successfully connected. Computed from CDR records where status = 'completed'. Industry target ≥ 95%."
              />
              <KPITile
                icon={<PhoneOff className="h-4 w-4" />}
                kpi={data.network_health.tch_drop_rate}
                format={(v) => `${v.toFixed(2)}`}
                info="Traffic Channel Drop Rate — percentage of established calls that dropped unexpectedly before the caller hung up. Derived from CDRs with is_dropped = true. Target ≤ 2%."
              />
              <KPITile
                icon={<Volume2 className="h-4 w-4" />}
                kpi={data.network_health.mos}
                format={(v) => `${v.toFixed(2)}`}
                info="Mean Opinion Score — average perceived voice quality on a 1–5 scale. Estimated from signal_strength and call_quality_score in CDR data. Target ≥ 3.5 (Good)."
              />
              <KPITile
                icon={<Wifi className="h-4 w-4" />}
                kpi={data.network_health.availability}
                format={(v) => `${v.toFixed(2)}`}
                info="Network Availability — percentage of towers reporting healthy status (signal > −100 dBm, drop rate < 5%). Towers with no recent CDRs are treated as unavailable. Target ≥ 99.5%."
              />
            </div>
          </Section>

          {/* SECTION 2: Revenue Assurance */}
          <Section
            title="Revenue Assurance"
            icon={<DollarSign className="h-4 w-4 text-amber-400" />}
            subtitle="Leakage detection and billing controls"
          >
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-3">
              <StatTile
                icon={<AlertTriangle className="h-4 w-4" />}
                label="Leakage Alerts"
                value={data.revenue_assurance.revenue_alerts.toString()}
                sub="Underbilling · zero-rate misuse"
                tone={data.revenue_assurance.revenue_alerts > 0 ? "amber" : "neutral"}
                info="Alerts from the Revenue Leakage AI agent. Detects calls where billed revenue is inconsistent with call duration and type — including under-billing, zero-revenue calls on paid services, and misconfigured rating rules. Each alert links to the specific CDR record."
              />
              <StatTile
                icon={<Pause className="h-4 w-4" />}
                label="Billing Holds"
                value={data.revenue_assurance.billing_holds.toString()}
                sub="Disputed charges paused"
                tone={data.revenue_assurance.billing_holds > 0 ? "amber" : "neutral"}
                info="'Hold Billing' actions executed by the action engine for revenue leakage alerts with risk score ≥ 65 and confidence ≥ 85%. Pauses the subscriber's billing cycle pending a tariff review. Operators can see held accounts in the Actions page."
              />
              <StatTile
                icon={<DollarSign className="h-4 w-4" />}
                label="Revenue At Risk"
                value={formatINR(data.revenue_assurance.revenue_at_risk_inr)}
                sub="Estimated leakage exposure"
                tone={
                  data.revenue_assurance.revenue_at_risk_inr === 0
                    ? "green"
                    : data.revenue_assurance.revenue_at_risk_inr >= 100_000
                    ? "red"
                    : "amber"
                }
                info="Sum of estimated_loss values reported by the Revenue Leakage agent in alert metadata. Represents total potential revenue lost if the detected leakage issues are not corrected. Populated only when the AI agent (Groq LLM or rule-based) calculates a specific loss figure per CDR."
              />
            </div>
          </Section>

          {/* SECTION 3: AI Performance */}
          <Section
            title="AI Performance"
            icon={<Bot className="h-4 w-4 text-violet-400" />}
            subtitle="Agent processing, automation, accuracy"
          >
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
              <StatTile
                icon={<Activity className="h-4 w-4" />}
                label="CDRs Analyzed"
                value={data.ai_performance.cdrs_analyzed.toLocaleString()}
                sub="Records processed in window"
                tone="neutral"
                info="Count of CDR (Call Detail Record) rows created within the selected time window. Each CDR is analyzed by all 5 AI agents (Fraud, Network Anomaly, Revenue Leakage, QoS, Churn). Total agent analyses = CDRs × 5 enabled agents."
              />
              <StatTile
                icon={<CheckCircle2 className="h-4 w-4" />}
                label="Auto-Resolved"
                value={data.ai_performance.auto_resolved.toString()}
                sub={`${data.ai_performance.total_resolved} total resolved`}
                tone={data.ai_performance.auto_resolved > 0 ? "green" : "neutral"}
                info="Alerts automatically resolved by the action engine without any human input (auto_resolved = true). This happens when an action rule matches and agent confidence exceeds the auto-approval threshold. High counts indicate effective AI-driven remediation."
              />
              <StatTile
                icon={<Bot className="h-4 w-4" />}
                label="% Auto-Resolved"
                value={`${data.ai_performance.auto_resolved_pct.toFixed(0)}%`}
                sub="Without human input"
                tone={
                  data.ai_performance.auto_resolved_pct >= 50
                    ? "green"
                    : data.ai_performance.auto_resolved_pct >= 25
                    ? "amber"
                    : "neutral"
                }
                info="Percentage of resolved alerts that were closed automatically by the AI action engine vs. requiring operator intervention. Formula: (auto_resolved ÷ total_resolved) × 100. Target > 50% for an efficient NOC. 0% means all resolutions were manual."
              />
              <StatTile
                icon={<CheckCircle2 className="h-4 w-4" />}
                label="Agent Precision"
                value={
                  data.ai_performance.agent_precision_pct === null
                    ? "—"
                    : `${data.ai_performance.agent_precision_pct.toFixed(0)}%`
                }
                sub={
                  data.ai_performance.agent_precision_pct === null
                    ? "Submit feedback on alerts to calculate"
                    : "True positives / feedback"
                }
                tone={
                  data.ai_performance.agent_precision_pct === null
                    ? "neutral"
                    : data.ai_performance.agent_precision_pct >= 90
                    ? "green"
                    : data.ai_performance.agent_precision_pct >= 75
                    ? "amber"
                    : "red"
                }
                info="AI agent precision = true positives ÷ (true positives + false positives) from operator feedback. Shows '—' until operators submit feedback via the thumbs-up / thumbs-down buttons on the Alerts page. Target ≥ 90%. Feedback helps tune agent thresholds over time."
              />
            </div>
          </Section>

          {/* SECTION 4: Tower Inspector */}
          <TowerInspector />

          {/* Footer */}
          <p className="text-[10px] text-muted-foreground text-center">
            Last refreshed: {new Date(data.computed_at).toLocaleString()} · Window: last {hours} hour(s)
          </p>
        </>
      ) : (
        <div className="rounded-xl border border-border/30 bg-card/20 p-8 text-center">
          <p className="text-sm text-muted-foreground">No scorecard data available yet.</p>
          <p className="text-xs text-muted-foreground mt-1">Process a batch or run a demo scenario to populate metrics.</p>
        </div>
      )}
    </div>
  );
}

/* ─── Tower Inspector ─────────────────────────────────────── */

interface TowerData {
  tower_id: string;
  name: string;
  region: string;
  status: string;
  health: string;
  signal: number;
  drop_rate: number;
  quality: number;
  latency: number;
  active_connections: number;
  success_rate: number;
  latitude?: number;
  longitude?: number;
}

const HEALTH_STYLES: Record<string, { bg: string; border: string; text: string; dot: string; label: string }> = {
  active:   { bg: "from-emerald-500/15 to-emerald-500/5", border: "border-emerald-500/30", text: "text-emerald-400", dot: "bg-emerald-400", label: "Healthy" },
  degraded: { bg: "from-amber-500/15 to-amber-500/5",     border: "border-amber-500/30",   text: "text-amber-400",   dot: "bg-amber-400",   label: "Degraded" },
  critical: { bg: "from-red-500/15 to-red-500/5",         border: "border-red-500/30",     text: "text-red-400",     dot: "bg-red-400",     label: "Critical" },
  offline:  { bg: "from-muted/15 to-muted/5",             border: "border-border/30",      text: "text-muted-foreground", dot: "bg-muted-foreground", label: "Offline" },
};

function TowerInspector() {
  const [query, setQuery] = useState("");
  const [tower, setTower] = useState<TowerData | null>(null);
  const [searching, setSearching] = useState(false);
  const [notFound, setNotFound] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  const handleSearch = async () => {
    const id = query.trim().toUpperCase();
    if (!id) return;
    setSearching(true);
    setNotFound(false);
    setTower(null);
    try {
      const r = await fetch(`${API_URL}/api/towers/`);
      if (!r.ok) { setNotFound(true); return; }
      const j = await r.json();
      const list: TowerData[] = j.data ?? j ?? [];
      const found = list.find(
        (t) => t.tower_id.toUpperCase() === id
      ) ?? null;
      if (!found) { setNotFound(true); return; }
      setTower(found);
    } catch {
      setNotFound(true);
    } finally {
      setSearching(false);
    }
  };

  const health = tower ? (HEALTH_STYLES[tower.health] ?? HEALTH_STYLES.offline) : null;

  return (
    <section className="rounded-xl border border-border/30 bg-card/20 p-4 space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Radio className="h-4 w-4 text-teal-400" />
          <h2 className="text-sm font-semibold text-foreground">Tower Inspector</h2>
        </div>
        <p className="text-[10px] text-muted-foreground">Enter a tower ID to view its health snapshot</p>
      </div>

      {/* Search input */}
      <div className="flex items-center gap-2">
        <div className="relative flex-1 max-w-xs">
          <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-muted-foreground pointer-events-none" />
          <input
            ref={inputRef}
            type="text"
            value={query}
            onChange={(e) => { setQuery(e.target.value); setNotFound(false); }}
            onKeyDown={(e) => e.key === "Enter" && handleSearch()}
            placeholder="e.g. TWR-001"
            className="w-full pl-8 pr-3 py-1.5 rounded-lg border border-border/40 bg-muted/20 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:border-teal-500/50 focus:ring-1 focus:ring-teal-500/30 transition-colors"
          />
        </div>
        <button
          onClick={handleSearch}
          disabled={searching || !query.trim()}
          className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-teal-500/15 border border-teal-500/30 text-teal-400 text-[11px] font-semibold hover:bg-teal-500/25 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
        >
          {searching ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Search className="h-3.5 w-3.5" />}
          {searching ? "Searching…" : "Inspect"}
        </button>
      </div>

      {/* Not found */}
      {notFound && (
        <div className="flex items-center gap-2 text-sm text-muted-foreground rounded-lg border border-border/30 bg-muted/10 px-4 py-3">
          <AlertTriangle className="h-4 w-4 text-amber-400 shrink-0" />
          <span>Tower <span className="font-mono font-semibold text-foreground">{query}</span> not found. Check the ID and try again.</span>
        </div>
      )}

      {/* Tower result */}
      {tower && health && (
        <div className={`rounded-lg border bg-gradient-to-br ${health.bg} ${health.border} p-4 space-y-4`}>
          {/* Tower identity row */}
          <div className="flex items-start justify-between gap-3">
            <div className="space-y-0.5">
              <div className="flex items-center gap-2">
                <span className={`h-2 w-2 rounded-full ${health.dot} animate-pulse`} />
                <p className="text-sm font-bold text-foreground font-mono">{tower.tower_id}</p>
                <span className={`text-[10px] font-semibold px-2 py-0.5 rounded-full border ${health.border} ${health.text} bg-transparent`}>
                  {health.label}
                </span>
              </div>
              {tower.name && (
                <p className="text-[11px] text-muted-foreground pl-4">{tower.name}</p>
              )}
            </div>
            {tower.region && (
              <div className="flex items-center gap-1 text-[10px] text-muted-foreground shrink-0">
                <MapPin className="h-3 w-3" />
                {tower.region}
              </div>
            )}
          </div>

          {/* KPI grid */}
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2">
            <TowerKPI
              icon={<Signal className="h-3.5 w-3.5" />}
              label="Signal"
              value={`${tower.signal} dBm`}
              tone={tower.signal >= -80 ? "green" : tower.signal >= -95 ? "amber" : "red"}
            />
            <TowerKPI
              icon={<TrendingDown className="h-3.5 w-3.5" />}
              label="Drop Rate"
              value={`${tower.drop_rate.toFixed(1)}%`}
              tone={tower.drop_rate <= 2 ? "green" : tower.drop_rate <= 5 ? "amber" : "red"}
            />
            <TowerKPI
              icon={<Volume2 className="h-3.5 w-3.5" />}
              label="Quality"
              value={`${tower.quality.toFixed(1)} / 5`}
              tone={tower.quality >= 3.5 ? "green" : tower.quality >= 2.5 ? "amber" : "red"}
            />
            <TowerKPI
              icon={<Gauge className="h-3.5 w-3.5" />}
              label="Latency"
              value={`${tower.latency} ms`}
              tone={tower.latency <= 50 ? "green" : tower.latency <= 120 ? "amber" : "red"}
            />
            <TowerKPI
              icon={<Users className="h-3.5 w-3.5" />}
              label="Connections"
              value={tower.active_connections.toLocaleString()}
              tone="neutral"
            />
            <TowerKPI
              icon={<CheckCircle2 className="h-3.5 w-3.5" />}
              label="Success Rate"
              value={`${tower.success_rate.toFixed(1)}%`}
              tone={tower.success_rate >= 95 ? "green" : tower.success_rate >= 85 ? "amber" : "red"}
            />
          </div>

          {/* Footer actions */}
          <div className="flex items-center gap-3 pt-1 border-t border-border/20">
            <Link
              href="/alerts"
              className="flex items-center gap-1.5 text-[11px] font-medium text-amber-400 hover:text-amber-300 transition-colors"
            >
              <AlertTriangle className="h-3 w-3" />
              View Alerts for {tower.tower_id}
            </Link>
            <span className="text-border/40">·</span>
            <Link
              href="/towers"
              className="flex items-center gap-1.5 text-[11px] font-medium text-teal-400 hover:text-teal-300 transition-colors"
            >
              <Radio className="h-3 w-3" />
              Tower Map
            </Link>
          </div>
        </div>
      )}

      {/* Placeholder when nothing searched */}
      {!tower && !notFound && !searching && (
        <div className="flex flex-col items-center justify-center py-8 text-muted-foreground">
          <Radio className="h-8 w-8 mb-2 opacity-20" />
          <p className="text-xs">Enter a tower ID above to inspect its health</p>
        </div>
      )}
    </section>
  );
}

function TowerKPI({
  icon,
  label,
  value,
  tone,
}: {
  icon: React.ReactNode;
  label: string;
  value: string;
  tone: "green" | "amber" | "red" | "neutral";
}) {
  const colors = {
    green:   { text: "text-emerald-400", sub: "text-emerald-400/60" },
    amber:   { text: "text-amber-400",   sub: "text-amber-400/60"   },
    red:     { text: "text-red-400",     sub: "text-red-400/60"     },
    neutral: { text: "text-foreground",  sub: "text-muted-foreground" },
  }[tone];

  return (
    <div className="rounded-lg bg-card/40 border border-border/20 p-2.5 space-y-1">
      <div className="flex items-center gap-1 text-muted-foreground">
        {icon}
        <span className="text-[9px] font-semibold uppercase tracking-wide">{label}</span>
      </div>
      <p className={`text-sm font-bold tabular-nums ${colors.text}`}>{value}</p>
    </div>
  );
}

/* ─── Section ─────────────────────────────────────────────── */

function Section({
  title,
  icon,
  subtitle,
  children,
}: {
  title: string;
  icon: React.ReactNode;
  subtitle: string;
  children: React.ReactNode;
}) {
  return (
    <section className="rounded-xl border border-border/30 bg-card/20 p-4">
      <div className="flex items-center justify-between mb-3">
        <div className="flex items-center gap-2">
          {icon}
          <h2 className="text-sm font-semibold text-foreground">{title}</h2>
        </div>
        <p className="text-[10px] text-muted-foreground">{subtitle}</p>
      </div>
      {children}
    </section>
  );
}

function KPITile({
  icon,
  kpi,
  format,
  info,
}: {
  icon: React.ReactNode;
  kpi: KPIValue;
  format: (v: number) => string;
  info?: string;
}) {
  const [showInfo, setShowInfo] = useState(false);
  const colors = GRADE_COLORS[kpi.grade];
  return (
    <div
      className={`relative rounded-lg border bg-gradient-to-br ${colors.bg} ${colors.border} p-3`}
      onClick={() => setShowInfo(false)}
    >
      {showInfo && (
        <div
          className="absolute inset-0 z-20 rounded-lg border border-border/60 bg-card/95 p-3 shadow-xl backdrop-blur-sm flex flex-col"
          onClick={(e) => e.stopPropagation()}
        >
          <div className="flex items-start justify-between mb-1.5">
            <p className="text-[10px] font-bold text-foreground leading-tight pr-2">{kpi.label}</p>
            <button
              onClick={() => setShowInfo(false)}
              className="shrink-0 text-muted-foreground hover:text-foreground transition-colors"
            >
              <X className="h-3 w-3" />
            </button>
          </div>
          <p className="text-[10px] text-muted-foreground leading-relaxed">{info}</p>
        </div>
      )}
      <div className="flex items-center justify-between mb-1.5">
        <div className="flex items-center gap-1.5">
          <span className={colors.text}>{icon}</span>
          <p className="text-[10px] font-semibold text-foreground/80">{kpi.label}</p>
        </div>
        <div className="flex items-center gap-1.5">
          <span className={`h-1.5 w-1.5 rounded-full ${colors.dot}`} />
          {info && (
            <button
              onClick={(e) => { e.stopPropagation(); setShowInfo(true); }}
              className="text-muted-foreground hover:text-foreground transition-colors"
              title="What does this show?"
            >
              <Info className="h-3 w-3" />
            </button>
          )}
        </div>
      </div>
      <div className="flex items-baseline gap-1">
        <p className={`text-2xl font-bold tabular-nums ${colors.text}`}>{format(kpi.value)}</p>
        <span className={`text-[10px] ${colors.text} opacity-70`}>{kpi.unit}</span>
      </div>
      <p className="text-[9px] text-muted-foreground mt-1">{kpi.description}</p>
    </div>
  );
}

function StatTile({
  icon,
  label,
  value,
  sub,
  tone,
  info,
}: {
  icon: React.ReactNode;
  label: string;
  value: string;
  sub: string;
  tone: "green" | "amber" | "red" | "neutral";
  info?: string;
}) {
  const [showInfo, setShowInfo] = useState(false);
  const colors = {
    green:   { bg: "from-emerald-500/15 to-emerald-500/5", border: "border-emerald-500/30", text: "text-emerald-400" },
    amber:   { bg: "from-amber-500/15 to-amber-500/5",     border: "border-amber-500/30",   text: "text-amber-400"   },
    red:     { bg: "from-red-500/15 to-red-500/5",         border: "border-red-500/30",     text: "text-red-400"     },
    neutral: { bg: "from-muted/15 to-muted/5",             border: "border-border/30",      text: "text-foreground"  },
  }[tone];
  return (
    <div
      className={`relative rounded-lg border bg-gradient-to-br ${colors.bg} ${colors.border} p-3`}
      onClick={() => setShowInfo(false)}
    >
      {showInfo && (
        <div
          className="absolute inset-0 z-20 rounded-lg border border-border/60 bg-card/95 p-3 shadow-xl backdrop-blur-sm flex flex-col"
          onClick={(e) => e.stopPropagation()}
        >
          <div className="flex items-start justify-between mb-1.5">
            <p className="text-[10px] font-bold text-foreground leading-tight pr-2">{label}</p>
            <button
              onClick={() => setShowInfo(false)}
              className="shrink-0 text-muted-foreground hover:text-foreground transition-colors"
            >
              <X className="h-3 w-3" />
            </button>
          </div>
          <p className="text-[10px] text-muted-foreground leading-relaxed">{info}</p>
        </div>
      )}
      <div className="flex items-center justify-between mb-1.5">
        <div className="flex items-center gap-1.5">
          <span className={colors.text}>{icon}</span>
          <p className="text-[10px] font-semibold text-foreground/80">{label}</p>
        </div>
        {info && (
          <button
            onClick={(e) => { e.stopPropagation(); setShowInfo(true); }}
            className="text-muted-foreground hover:text-foreground transition-colors"
            title="What does this show?"
          >
            <Info className="h-3 w-3" />
          </button>
        )}
      </div>
      <p className={`text-2xl font-bold tabular-nums ${colors.text}`}>{value}</p>
      <p className="text-[9px] text-muted-foreground mt-1">{sub}</p>
    </div>
  );
}
