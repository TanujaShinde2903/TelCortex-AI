"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { apiFetch } from "@/lib/utils";
import type { CommandCenterSnapshot, MultiAgentOrchestration } from "@/lib/command-center-types";
import { useDemoExecutive } from "@/contexts/DemoExecutiveContext";
import {
  buildOperationalSummaryExport,
  downloadTextFile,
  openPrintableBriefing,
} from "@/lib/export-operational-summary";
import CommandCenterHero from "@/components/command-center/CommandCenterHero";
import LiveIncidentIntelligence from "@/components/command-center/LiveIncidentIntelligence";
import ExecutiveRiskPanel from "@/components/command-center/ExecutiveRiskPanel";
import ExecutiveRiskBreakdown from "@/components/command-center/ExecutiveRiskBreakdown";
import AIRecommendedActions from "@/components/command-center/AIRecommendedActions";
import PredictiveNetworkPanel from "@/components/command-center/PredictiveNetworkPanel";
import BusinessImpactSimulationPanel from "@/components/command-center/BusinessImpactSimulation";
import AIOperationsTimeline from "@/components/command-center/AIOperationsTimeline";
import OrchestrationStatusStrip from "@/components/command-center/OrchestrationStatusStrip";
import UnifiedDecisionBanner from "@/components/command-center/UnifiedDecisionBanner";
import AgentCollaborationMatrix from "@/components/command-center/AgentCollaborationMatrix";
import ConsensusDetailsPanel from "@/components/command-center/ConsensusDetailsPanel";
import ValidationStatusDashboard from "@/components/command-center/ValidationStatusDashboard";
import ExecutiveAISummaryPanel from "@/components/command-center/ExecutiveAISummaryPanel";
import { resolveConsensusDetails } from "@/lib/consensus-details";
import StorySection from "@/components/command-center/StorySection";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  ChevronRight,
  Download,
  GitBranch,
  Loader2,
  Presentation,
  Printer,
  Sparkles,
  TrendingUp,
  Zap,
} from "lucide-react";
import { useSocketContext } from "@/contexts/SocketContext";
import { ProvenanceProvider } from "@/contexts/ProvenanceContext";
import ProvenanceTrigger from "@/components/command-center/ProvenanceTrigger";

/* ─────────────────────────────────────────────────────────── */
/*  Empty defaults                                             */
/* ─────────────────────────────────────────────────────────── */
const EMPTY_ORCH: MultiAgentOrchestration = {
  agents: [],
  collaboration_edges: [],
  consensus: {
    per_agent_confidence: {},
    unified_decision_confidence: 0,
    agreement_strength: 0,
    confidence_spread: 0,
    divergent_intelligence: [],
  },
  unified_decision: {
    statement: "Awaiting multi-agent orchestration synthesis…",
    leading_agents: [],
    synthesis_stage: "converging",
  },
  executive_ai_summary: {
    headline: "",
    operational_posture: "",
    business_risk_outlook: "",
    executive_attention_areas: [],
    stabilization_outlook: "",
  },
  orchestration_meta: {
    active_agent_count: 0,
    total_agents: 7,
    pulse_agent_ids: [],
    synthesis_stage: "converging",
    collaboration_pathways: 0,
  },
};

const EMPTY: CommandCenterSnapshot = {
  generated_at: "",
  metrics_summary: {},
  incident_intelligence: [],
  executive_risk: {
    operational_risk_score: 0,
    business_impact_severity: "moderate",
    trend: "stable",
    estimated_churn_exposure_pct: 0,
    impacted_subscribers: 0,
    sla_penalty_exposure: 0,
    open_incident_tickets: 0,
    service_degradation_zones: [],
  },
  recommended_actions: [],
  predictive_insights: [],
  business_impact_simulation: {
    horizon_hours: 2,
    projected_subscribers_affected: 0,
    churn_risk_delta_pct: 0,
    sla_penalty_exposure_delta_pct: 0,
    support_escalation_volume_delta_pct: 0,
    operational_risk_amplification: 1,
    narrative: "Awaiting live synthesis…",
    model_confidence: 0,
  },
  operations_timeline: [],
  sla_headline: {},
};

/* ─────────────────────────────────────────────────────────── */
/*  Skeleton                                                   */
/* ─────────────────────────────────────────────────────────── */
function CommandCenterSkeleton() {
  return (
    <div className="max-w-[1680px] mx-auto px-4 md:px-6 space-y-8 pb-12 animate-fade-up">
      <div className="h-36 rounded-2xl bg-muted/20 border border-border/30" />
      <div className="grid grid-cols-4 gap-4">
        {[1, 2, 3, 4].map((i) => (
          <div key={i} className="h-28 rounded-xl bg-muted/15 border border-border/25 animate-synthesis-subtle" />
        ))}
      </div>
      <div className="h-80 rounded-xl bg-muted/15 border border-border/25 animate-synthesis-subtle" />
      <p className="text-sm text-muted-foreground text-center flex items-center justify-center gap-2">
        <Loader2 className="h-4 w-4 animate-spin text-teal-400" />
        Synthesizing operational intelligence…
      </p>
    </div>
  );
}

/* ─────────────────────────────────────────────────────────── */
/*  Step card config                                           */
/* ─────────────────────────────────────────────────────────── */
type StepNum = 1 | 2 | 3 | 4;

const STEP_CONFIG: Record<
  StepNum,
  {
    eyebrow: string;
    title: string;
    Icon: typeof Activity;
    iconColor: string;
    activeBorder: string;
    activeBg: string;
    activeIconBg: string;
    dotColor: string;
  }
> = {
  1: {
    eyebrow: "Detection",
    title: "Correlated incident intelligence",
    Icon: AlertTriangle,
    iconColor: "text-red-400",
    activeBorder: "border-red-500/50",
    activeBg: "bg-red-500/8",
    activeIconBg: "bg-red-500/15 border-red-500/30",
    dotColor: "bg-red-400",
  },
  2: {
    eyebrow: "Forecast",
    title: "Predictive escalation intelligence",
    Icon: Activity,
    iconColor: "text-cyan-400",
    activeBorder: "border-cyan-500/50",
    activeBg: "bg-cyan-500/8",
    activeIconBg: "bg-cyan-500/15 border-cyan-500/30",
    dotColor: "bg-cyan-400",
  },
  3: {
    eyebrow: "Coordination",
    title: "Multi-agent collaboration",
    Icon: GitBranch,
    iconColor: "text-violet-400",
    activeBorder: "border-violet-500/50",
    activeBg: "bg-violet-500/8",
    activeIconBg: "bg-violet-500/15 border-violet-500/30",
    dotColor: "bg-violet-400",
  },
  4: {
    eyebrow: "Impact & Recovery",
    title: "Business simulation & timeline",
    Icon: TrendingUp,
    iconColor: "text-amber-400",
    activeBorder: "border-amber-500/50",
    activeBg: "bg-amber-500/8",
    activeIconBg: "bg-amber-500/15 border-amber-500/30",
    dotColor: "bg-amber-400",
  },
};

const STEP_PROVENANCE_IDS: Record<StepNum, string[]> = {
  1: ["step.1.incidents", "step.1.risk_score", "step.1.open_tickets"],
  2: ["step.2.forecasts", "step.2.top_probability"],
  3: ["step.3.active_agents", "step.3.consensus"],
  4: ["step.4.revenue_at_risk", "step.4.timeline_events"],
};

function StepCard({
  step,
  isActive,
  onClick,
  stats,
}: {
  step: StepNum;
  isActive: boolean;
  onClick: () => void;
  stats: { label: string; value: string }[];
}) {
  const cfg = STEP_CONFIG[step];
  const Icon = cfg.Icon;
  const provIds = STEP_PROVENANCE_IDS[step];

  return (
    <button
      type="button"
      onClick={onClick}
      title={isActive ? "Click to collapse" : `Click to open ${cfg.eyebrow}`}
      className={`w-full text-left rounded-xl border p-4 transition-all duration-300 group relative overflow-hidden ${
        isActive
          ? `${cfg.activeBorder} ${cfg.activeBg} scale-[1.02]`
          : "border-border/35 bg-card/20 hover:bg-card/35 hover:border-border/55 opacity-70 hover:opacity-100"
      }`}
    >
      {/* Glow strip on active */}
      {isActive && (
        <div className={`absolute inset-y-0 left-0 w-0.5 rounded-full ${cfg.dotColor}`} />
      )}

      {/* Top row: icon + step badge + active indicator */}
      <div className="flex items-center justify-between gap-2 mb-3">
        <div className="flex items-center gap-2">
          <div className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border ${isActive ? cfg.activeIconBg : "border-border/30 bg-muted/10"}`}>
            <Icon className={`h-4 w-4 ${isActive ? cfg.iconColor : "text-muted-foreground"}`} />
          </div>
          <div>
            <p className={`text-[9px] font-black uppercase tracking-[0.12em] ${isActive ? cfg.iconColor : "text-muted-foreground"}`}>
              {cfg.eyebrow}
            </p>
            <p className="text-[10px] font-mono text-muted-foreground/60">Step {step}</p>
          </div>
        </div>
        {isActive && (
          <span className={`h-2 w-2 rounded-full ${cfg.dotColor} animate-pulse shrink-0`} />
        )}
      </div>

      {/* Stats */}
      <div className="space-y-1.5">
        {stats.map((s, i) => (
          <div key={s.label} className="flex items-center justify-between gap-2">
            <span className="text-[9px] text-muted-foreground truncate flex items-center gap-0.5">
              {s.label}
              {provIds[i] && <ProvenanceTrigger id={provIds[i]} size="xs" />}
            </span>
            <span className={`text-[11px] font-bold tabular-nums shrink-0 ${isActive ? cfg.iconColor : "text-foreground/70"}`}>
              {s.value}
            </span>
          </div>
        ))}
      </div>

      {/* Title at bottom */}
      <p className={`mt-3 text-[11px] font-semibold leading-snug ${isActive ? "text-foreground" : "text-foreground/50"}`}>
        {cfg.title}
      </p>
    </button>
  );
}

/* ─────────────────────────────────────────────────────────── */
/*  Main page                                                  */
/* ─────────────────────────────────────────────────────────── */
export default function CommandCenterPage() {
  const { executiveMode, setExecutiveMode } = useDemoExecutive();
  const { socket } = useSocketContext();
  const [snapshot, setSnapshot] = useState<CommandCenterSnapshot | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  // null = no card selected (content hidden until user clicks a card)
  const [activeStep, setActiveStep] = useState<StepNum | null>(null);
  const [sessionActionCount, setSessionActionCount] = useState(0);
  const [runResult, setRunResult] = useState<{ processed: number; actions_created: number; auto_executed: number } | null>(null);
  const [running, setRunning] = useState(false);

  const load = useCallback(async () => {
    try {
      setError(null);
      const res = await apiFetch<CommandCenterSnapshot>("/api/command-center/snapshot");
      setSnapshot(res.data);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load Command Center");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
    const t = setInterval(load, 20000);
    return () => clearInterval(t);
  }, [load]);

  // Socket.IO: track live action events and auto-refresh snapshot
  useEffect(() => {
    if (!socket) return;

    const onActionEvent = (evt: { type: string; action?: { action_type?: string } }) => {
      if (evt.type === "action_executed") {
        setSessionActionCount((c) => c + 1);
        setTimeout(() => load(), 1500);
      }
    };
    const onRemediationCompleted = () => { load(); };

    socket.on("action_event", onActionEvent);
    socket.on("remediation_completed", onRemediationCompleted);
    return () => {
      socket.off("action_event", onActionEvent);
      socket.off("remediation_completed", onRemediationCompleted);
    };
  }, [socket, load]);

  const handleRunOnAlerts = async () => {
    setRunning(true);
    const r = await apiFetch<{ processed: number; actions_created: number; auto_executed: number }>(
      "/api/command-center/run-on-active-alerts",
      { method: "POST" }
    );
    setRunResult(r?.data ?? null);
    setRunning(false);
    setTimeout(() => load(), 2000);
  };

  const data = snapshot ?? EMPTY;
  const orch = data.multi_agent_orchestration ?? EMPTY_ORCH;
  const consensusDetails = resolveConsensusDetails(orch);

  const exportLabel = data.generated_at
    ? new Date(data.generated_at.replace(/Z$/, "")).toLocaleString()
    : "—";

  /* ── Per-step stats ────────────────────────────────────── */
  const topForecastPct = data.predictive_insights.length > 0
    ? Math.max(...data.predictive_insights.map((p) => p.probability_pct ?? Math.round(p.confidence * 100)))
    : 0;

  const revAtRisk = (() => {
    const { estimated_churn_exposure_pct: churnPct, impacted_subscribers: subs } = data.executive_risk;
    const raw = Math.round(230 * (churnPct / 100) * subs * 12);
    if (raw === 0) return "—";
    return raw >= 10_000_000
      ? `₹${(raw / 10_000_000).toFixed(1)} Cr`
      : `₹${(raw / 100_000).toFixed(1)} L`;
  })();

  const stepStats: Record<StepNum, { label: string; value: string }[]> = {
    1: [
      { label: "Live incidents",  value: String(data.incident_intelligence.length) },
      { label: "Risk score",      value: String(data.executive_risk.operational_risk_score) },
      { label: "Open tickets",    value: String(data.executive_risk.open_incident_tickets) },
    ],
    2: [
      { label: "Forecasts",       value: String(data.predictive_insights.length) },
      { label: "Top probability", value: topForecastPct > 0 ? `${topForecastPct}%` : "—" },
    ],
    3: [
      { label: "Active agents",   value: String(orch.orchestration_meta.active_agent_count) },
      { label: "Consensus",       value: `${(orch.consensus.unified_decision_confidence * 100).toFixed(0)}%` },
      { label: "Collab paths",    value: String(orch.orchestration_meta.collaboration_pathways) },
    ],
    4: [
      { label: "Revenue at risk", value: revAtRisk },
      { label: "Timeline events", value: String(data.operations_timeline.length) },
    ],
  };

  if (loading && !snapshot) {
    return <CommandCenterSkeleton />;
  }

  return (
    <ProvenanceProvider snapshot={data}>
    <div className="max-w-[1680px] mx-auto px-4 md:px-6 space-y-6 md:space-y-8 pb-14">
      {error && (
        <div className="rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-300">
          {error}
        </div>
      )}

      {/* Controls row */}
      <div className="flex flex-wrap items-center justify-end gap-3 pt-1">
        <label className="inline-flex items-center gap-2 text-[11px] text-muted-foreground cursor-pointer select-none">
          <input
            type="checkbox"
            checked={executiveMode}
            onChange={(e) => setExecutiveMode(e.target.checked)}
            className="rounded border-border"
          />
          <Presentation className="h-3.5 w-3.5" />
          Executive mode
        </label>
        {snapshot && (
          <>
            <button
              type="button"
              onClick={() =>
                downloadTextFile(
                  `telcortex-operational-summary-${Date.now()}.txt`,
                  buildOperationalSummaryExport(snapshot, exportLabel)
                )
              }
              className="inline-flex items-center gap-1 text-[11px] font-medium text-muted-foreground hover:text-teal-400 transition-colors"
            >
              <Download className="h-3.5 w-3.5" />
              Export summary
            </button>
            <button
              type="button"
              onClick={() =>
                openPrintableBriefing(
                  "TelCortex AI — Operational summary",
                  buildOperationalSummaryExport(snapshot, exportLabel)
                )
              }
              className="inline-flex items-center gap-1 text-[11px] font-medium text-muted-foreground hover:text-teal-400 transition-colors"
            >
              <Printer className="h-3.5 w-3.5" />
              Print / PDF
            </button>
          </>
        )}
        <Link
          href="/command-center/copilot"
          className="inline-flex items-center gap-1 text-[11px] font-semibold text-violet-400/90 hover:text-violet-300 transition-colors"
        >
          <Sparkles className="h-3.5 w-3.5" />
          Executive Copilot
          <ChevronRight className="h-3.5 w-3.5 opacity-70" />
        </Link>
      </div>

      <CommandCenterHero generatedAt={data.generated_at || null} />

      {/* Validation status — all four Command Center sections */}
      <div className="rounded-2xl border border-border/25 bg-card/10 p-4 md:p-5">
        <ValidationStatusDashboard dashboard={data.validation_status} />
      </div>

      {/* Live orchestration block */}
      <div
        key={data.generated_at || "loading"}
        className="space-y-5 rounded-2xl border border-border/25 bg-card/10 p-4 md:p-5"
      >
        <div className="flex items-center gap-2 text-[10px] font-bold uppercase tracking-wider text-teal-400/90 animate-synthesis-subtle w-fit">
          <span className="h-1 w-1 rounded-full bg-teal-400" />
          Live orchestration &amp; unified decision
        </div>
        <OrchestrationStatusStrip meta={orch.orchestration_meta} agents={orch.agents} />
        <UnifiedDecisionBanner decision={orch.unified_decision} />
      </div>

      {/* Session action counter strip */}
      {sessionActionCount > 0 && (
        <div className="rounded-lg border border-emerald-500/25 bg-emerald-500/8 px-4 py-2 flex items-center gap-2 text-[11px] text-emerald-400 font-semibold">
          <CheckCircle2 className="h-4 w-4" />
          {sessionActionCount} action{sessionActionCount !== 1 ? "s" : ""} executed this session
          {runResult && ` — ${runResult.auto_executed} auto, ${runResult.actions_created} total on ${runResult.processed} alerts`}
        </div>
      )}

      {/* ── 4-card step switcher ─────────────────────────────── */}
      <div>
        <p className="text-[9px] font-bold uppercase tracking-wider text-muted-foreground mb-2.5">
          Select a section to explore
        </p>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          {([1, 2, 3, 4] as StepNum[]).map((step) => (
            <StepCard
              key={step}
              step={step}
              isActive={activeStep === step}
              onClick={() => setActiveStep((prev) => (prev === step ? null : step))}
              stats={stepStats[step]}
            />
          ))}
        </div>
      </div>

      {/* ── Swappable section content (only when a card is active) ── */}
      {activeStep !== null && (
        <div key={activeStep} className="animate-fade-up space-y-5">

          {/* Step 1: Detection */}
          {activeStep === 1 && (
            <StorySection step={1} eyebrow="Detection" title="Correlated incident intelligence" className="space-y-5">
              <div className="grid grid-cols-1 xl:grid-cols-3 gap-6 md:gap-8">
                <div className="xl:col-span-2">
                  <LiveIncidentIntelligence items={data.incident_intelligence} executiveMode={executiveMode} />
                </div>
                <div className="space-y-6">
                  <ExecutiveRiskPanel
                    risk={data.executive_risk}
                    slaCompliance={data.sla_headline?.overall_compliance}
                    slaHeadline={data.sla_headline}
                  />
                  <ExecutiveRiskBreakdown risk={data.executive_risk} />
                  <AIRecommendedActions actions={data.recommended_actions} executiveMode={executiveMode} />
                </div>
              </div>
            </StorySection>
          )}

          {/* Step 2: Forecast */}
          {activeStep === 2 && (
            <StorySection step={2} eyebrow="Forecast" title="Predictive escalation intelligence" className="space-y-5">
              <PredictiveNetworkPanel insights={data.predictive_insights} executiveMode={executiveMode} />
            </StorySection>
          )}

          {/* Step 3: Coordination */}
          {activeStep === 3 && (
            <StorySection
              step={3}
              eyebrow="Coordination"
              title="Multi-agent collaboration &amp; executive narrative"
              className="space-y-5"
            >
              {/* Run Agents button */}
              <div className="flex flex-wrap items-center gap-3">
                <button
                  onClick={handleRunOnAlerts}
                  disabled={running}
                  className="rounded-lg border border-violet-500/30 bg-violet-500/10 text-violet-300 px-4 py-2 text-sm font-semibold hover:bg-violet-500/20 transition-colors disabled:opacity-50 flex items-center gap-2"
                >
                  <Zap className="h-4 w-4" />
                  {running ? "Running agent analysis…" : "Run Agent Analysis on Active Alerts"}
                </button>
                {runResult && (
                  <p className="text-[11px] text-muted-foreground">
                    Processed {runResult.processed} alerts · {runResult.actions_created} actions created · {runResult.auto_executed} auto-executed
                  </p>
                )}
              </div>

              {consensusDetails && (
                <ConsensusDetailsPanel details={consensusDetails} />
              )}

              <div className="grid grid-cols-1 xl:grid-cols-5 gap-6 md:gap-8">
                <div className="xl:col-span-2">
                  <ExecutiveAISummaryPanel summary={orch.executive_ai_summary} />
                </div>
                <div className="xl:col-span-3">
                  <AgentCollaborationMatrix data={orch} executiveMode={executiveMode} />
                </div>
              </div>
            </StorySection>
          )}

          {/* Step 4: Impact & Recovery */}
          {activeStep === 4 && (
            <StorySection
              step={4}
              eyebrow="Impact & recovery"
              title="Business simulation &amp; operations timeline"
              className="space-y-5"
            >
              <div className="grid grid-cols-1 xl:grid-cols-5 gap-6 md:gap-8">
                <div className="xl:col-span-3">
                  <BusinessImpactSimulationPanel data={data.business_impact_simulation} />
                </div>
                <div className="xl:col-span-2">
                  <AIOperationsTimeline events={data.operations_timeline} />
                </div>
              </div>
            </StorySection>
          )}

        </div>
      )}

      {/* Copilot CTA */}
      <div className="rounded-xl border border-dashed border-violet-500/25 bg-violet-500/5 px-4 py-4 flex flex-wrap items-center justify-between gap-3">
        <p className="text-[12px] text-muted-foreground max-w-xl leading-relaxed">
          <span className="font-semibold text-foreground/90">Need a leadership briefing?</span>{" "}
          Use{" "}
          <Link href="/command-center/copilot" className="text-violet-400 hover:underline font-medium">
            Executive AI Copilot
          </Link>{" "}
          for conversational synthesis and one-click export or print.
        </p>
        <Link
          href="/command-center/copilot"
          className="inline-flex items-center gap-1.5 rounded-lg bg-violet-600/85 hover:bg-violet-600 text-white text-sm font-semibold px-3 py-2 transition-colors"
        >
          <Sparkles className="h-4 w-4" />
          Open Copilot
        </Link>
      </div>
    </div>
    </ProvenanceProvider>
  );
}
