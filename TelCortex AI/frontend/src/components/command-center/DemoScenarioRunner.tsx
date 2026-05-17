"use client";

import { useEffect, useRef, useState } from "react";
import {
  Play, CheckCircle2, AlertTriangle, Zap, ShieldCheck,
  Loader2, ChevronRight, RotateCcw, Ban, Wrench, RefreshCw,
} from "lucide-react";
import { API_URL } from "@/lib/utils";
import { getSocket } from "@/lib/socket";

interface DemoEvent {
  id: string;
  icon: React.ReactNode;
  label: string;
  detail: string;
  time: string;
  type: "info" | "warning" | "success" | "action";
}

interface DemoSummary {
  detectedCount: number;
  autoResolvedCount: number;
  actionsCount: number;
  batchId: string;
}

const SCENARIOS = [
  {
    key: "fraud_burst",
    label: "Fraud Burst",
    description: "SIM-box + premium rate abuse",
    color: "text-red-400",
    bgColor: "bg-red-500/10 border-red-500/30",
    activeBg: "bg-red-500/20 border-red-500/50",
  },
  {
    key: "network_degradation",
    label: "Network Outage",
    description: "Signal drop + tower congestion",
    color: "text-amber-400",
    bgColor: "bg-amber-500/10 border-amber-500/30",
    activeBg: "bg-amber-500/20 border-amber-500/50",
  },
  {
    key: "revenue_leakage",
    label: "Revenue Leakage",
    description: "Billing gaps + zero-rated abuse",
    color: "text-violet-400",
    bgColor: "bg-violet-500/10 border-violet-500/30",
    activeBg: "bg-violet-500/20 border-violet-500/50",
  },
];

const ACTION_ICON_MAP: Record<string, React.ReactNode> = {
  block_sim: <Ban className="h-3 w-3 text-red-400" />,
  block_number: <Ban className="h-3 w-3 text-red-400" />,
  reroute_traffic: <RefreshCw className="h-3 w-3 text-cyan-400" />,
  schedule_maintenance: <Wrench className="h-3 w-3 text-amber-400" />,
  hold_billing: <Zap className="h-3 w-3 text-violet-400" />,
  offer_retention: <Zap className="h-3 w-3 text-emerald-400" />,
  escalate_priority: <AlertTriangle className="h-3 w-3 text-red-400" />,
};

const ACTION_LABEL_MAP: Record<string, string> = {
  block_sim: "SIM auto-blocked",
  block_number: "Number auto-blocked",
  reroute_traffic: "Traffic auto-rerouted",
  schedule_maintenance: "Maintenance auto-scheduled",
  hold_billing: "Billing auto-held",
  offer_retention: "Retention offer auto-sent",
  escalate_priority: "Auto-escalated to fraud team",
};

export default function DemoScenarioRunner() {
  const [selectedScenario, setSelectedScenario] = useState(SCENARIOS[0].key);
  const [running, setRunning] = useState(false);
  const [done, setDone] = useState(false);
  const [events, setEvents] = useState<DemoEvent[]>([]);
  const [summary, setSummary] = useState<DemoSummary | null>(null);
  const feedRef = useRef<HTMLDivElement>(null);

  const counters = useRef({ detected: 0, autoResolved: 0, actions: 0 });
  const batchIdRef = useRef<string | null>(null);
  const timeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const addEvent = (event: Omit<DemoEvent, "id" | "time">) => {
    setEvents((prev) => [
      ...prev.slice(-29),
      {
        ...event,
        id: `${Date.now()}-${Math.random()}`,
        time: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" }),
      },
    ]);
    setTimeout(() => {
      feedRef.current?.scrollTo({ top: feedRef.current.scrollHeight, behavior: "smooth" });
    }, 50);
  };

  useEffect(() => {
    if (!running) return;

    const socket = getSocket();

    const onAgentEvent = (data: { type: string; agent_type?: string; batch_id?: string; risk_score?: number }) => {
      if (data.batch_id && data.batch_id !== batchIdRef.current) return;
      if (data.type === "agent_completed" && data.agent_type) {
        const label = data.agent_type.replace(/_/g, " ");
        const risk = data.risk_score ?? 0;
        if (risk >= 25) {
          addEvent({
            icon: <AlertTriangle className="h-3 w-3 text-amber-400" />,
            label: `${label} — anomaly detected`,
            detail: `Risk score: ${risk}`,
            type: "warning",
          });
        }
      }
    };

    const onAlertEvent = (data: { type: string; alert?: { title: string; agent_type: string; severity: string }; batch_id?: string; count?: number }) => {
      if (data.batch_id && data.batch_id !== batchIdRef.current) return;
      if (data.type === "new_alert" && data.alert) {
        counters.current.detected++;
        addEvent({
          icon: <AlertTriangle className="h-3 w-3 text-red-400" />,
          label: `Alert: ${data.alert.title.slice(0, 50)}`,
          detail: `${data.alert.severity.toUpperCase()} — ${data.alert.agent_type.replace(/_/g, " ")}`,
          type: "warning",
        });
      } else if (data.type === "alert_resolved") {
        addEvent({
          icon: <CheckCircle2 className="h-3 w-3 text-emerald-400" />,
          label: "Alert auto-resolved",
          detail: "Issue closed without operator intervention",
          type: "success",
        });
      }
    };

    const onActionEvent = (data: { type: string; action?: { action_type: string; auto_approved: boolean; status: string } }) => {
      if (data.type === "action_executed" && data.action) {
        counters.current.actions++;
        const label = ACTION_LABEL_MAP[data.action.action_type] || data.action.action_type.replace(/_/g, " ");
        const icon = ACTION_ICON_MAP[data.action.action_type] || <Zap className="h-3 w-3 text-teal-400" />;
        addEvent({
          icon,
          label,
          detail: data.action.auto_approved ? "Confidence threshold met — zero human clicks" : "Manually executed",
          type: "action",
        });
      }
    };

    const onRemediationCompleted = (data: { alert_id: number; action_type: string; auto_resolved: boolean }) => {
      if (data.auto_resolved) {
        counters.current.autoResolved++;
        addEvent({
          icon: <ShieldCheck className="h-3 w-3 text-emerald-400" />,
          label: `Issue #${data.alert_id} fully resolved`,
          detail: `${ACTION_LABEL_MAP[data.action_type] || data.action_type.replace(/_/g, " ")} — loop closed`,
          type: "success",
        });
      }
    };

    const onBatchEvent = (data: { type: string; batch_id: string }) => {
      if (data.batch_id !== batchIdRef.current) return;
      if (data.type === "batch_completed") {
        if (timeoutRef.current) clearTimeout(timeoutRef.current);
        timeoutRef.current = setTimeout(() => {
          addEvent({
            icon: <CheckCircle2 className="h-3 w-3 text-teal-400" />,
            label: "Demo scenario complete",
            detail: `${counters.current.detected} detected · ${counters.current.actions} actions · ${counters.current.autoResolved} auto-resolved`,
            type: "success",
          });
          setSummary({
            detectedCount: counters.current.detected,
            autoResolvedCount: counters.current.autoResolved,
            actionsCount: counters.current.actions,
            batchId: batchIdRef.current ?? "",
          });
          setRunning(false);
          setDone(true);
        }, 2000);
      }
    };

    socket.on("agent_event", onAgentEvent);
    socket.on("alert_event", onAlertEvent);
    socket.on("action_event", onActionEvent);
    socket.on("remediation_completed", onRemediationCompleted);
    socket.on("batch_event", onBatchEvent);

    return () => {
      socket.off("agent_event", onAgentEvent);
      socket.off("alert_event", onAlertEvent);
      socket.off("action_event", onActionEvent);
      socket.off("remediation_completed", onRemediationCompleted);
      socket.off("batch_event", onBatchEvent);
      if (timeoutRef.current) clearTimeout(timeoutRef.current);
    };
  }, [running]);

  const handleRun = async () => {
    setEvents([]);
    setSummary(null);
    setDone(false);
    counters.current = { detected: 0, autoResolved: 0, actions: 0 };
    batchIdRef.current = null;
    setRunning(true);

    addEvent({
      icon: <Play className="h-3 w-3 text-teal-400" />,
      label: `Starting scenario: ${SCENARIOS.find((s) => s.key === selectedScenario)?.label}`,
      detail: "Generating CDRs and routing to AI agents…",
      type: "info",
    });

    try {
      const res = await fetch(`${API_URL}/api/cdr/demo`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ num_records: 50, scenario: selectedScenario }),
      });
      const json = await res.json();
      const batchId = json.data?.batch_id;
      batchIdRef.current = batchId;

      addEvent({
        icon: <Loader2 className="h-3 w-3 text-blue-400 animate-spin" />,
        label: `${json.data?.record_count ?? 50} CDRs injected into the pipeline`,
        detail: `Batch ${batchId?.slice(0, 8)}… — 5 agents analyzing in parallel`,
        type: "info",
      });
    } catch {
      addEvent({
        icon: <AlertTriangle className="h-3 w-3 text-red-400" />,
        label: "Demo failed to start",
        detail: "Check that the backend is running on port 4444",
        type: "warning",
      });
      setRunning(false);
    }
  };

  const handleReset = () => {
    setEvents([]);
    setSummary(null);
    setDone(false);
    counters.current = { detected: 0, autoResolved: 0, actions: 0 };
    batchIdRef.current = null;
  };

  const EVENT_COLORS: Record<DemoEvent["type"], string> = {
    info: "text-muted-foreground",
    warning: "text-amber-300",
    success: "text-emerald-300",
    action: "text-teal-300",
  };

  return (
    <div className="rounded-xl border border-border/35 bg-card/20 overflow-hidden">
      {/* Header */}
      <div className="flex items-center justify-between px-4 py-3 border-b border-border/25 bg-muted/10">
        <div className="flex items-center gap-2">
          <div className="h-2 w-2 rounded-full bg-teal-400 animate-pulse" />
          <span className="text-[11px] font-bold uppercase tracking-wider text-teal-400">Live Demo Runner</span>
        </div>
        {done && (
          <button
            type="button"
            onClick={handleReset}
            className="flex items-center gap-1 text-[10px] text-muted-foreground hover:text-foreground transition-colors"
          >
            <RotateCcw className="h-3 w-3" /> Reset
          </button>
        )}
      </div>

      <div className="p-4 space-y-4">
        {/* Scenario selector */}
        <div className="grid grid-cols-3 gap-2">
          {SCENARIOS.map((scenario) => (
            <button
              key={scenario.key}
              type="button"
              onClick={() => !running && setSelectedScenario(scenario.key)}
              disabled={running}
              className={`rounded-lg border p-2.5 text-left transition-all ${
                selectedScenario === scenario.key ? scenario.activeBg : scenario.bgColor
              } disabled:opacity-50 disabled:cursor-not-allowed`}
            >
              <p className={`text-[10px] font-bold ${scenario.color}`}>{scenario.label}</p>
              <p className="text-[9px] text-muted-foreground mt-0.5 leading-tight">{scenario.description}</p>
            </button>
          ))}
        </div>

        {/* Run button */}
        <button
          type="button"
          onClick={handleRun}
          disabled={running}
          className="w-full flex items-center justify-center gap-2 rounded-lg bg-teal-600/80 hover:bg-teal-600 disabled:bg-muted/30 disabled:text-muted-foreground text-white text-xs font-semibold px-4 py-2.5 transition-colors"
        >
          {running ? (
            <>
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
              Running demo…
            </>
          ) : (
            <>
              <Play className="h-3.5 w-3.5" />
              Run Live Demo
            </>
          )}
        </button>

        {/* Live event feed */}
        {events.length > 0 && (
          <div
            ref={feedRef}
            className="max-h-48 overflow-y-auto space-y-1 rounded-lg bg-black/30 border border-border/20 p-2.5 font-mono"
          >
            {events.map((ev) => (
              <div key={ev.id} className="flex items-start gap-2 text-[9px]">
                <span className="text-muted-foreground/60 shrink-0 mt-0.5">{ev.time}</span>
                <span className="shrink-0 mt-0.5">{ev.icon}</span>
                <div className="min-w-0">
                  <span className={`font-semibold ${EVENT_COLORS[ev.type]}`}>{ev.label}</span>
                  {ev.detail && (
                    <span className="text-muted-foreground/70"> — {ev.detail}</span>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}

        {/* Summary card */}
        {summary && (
          <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-3 space-y-2">
            <div className="flex items-center gap-1.5">
              <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" />
              <span className="text-[11px] font-bold text-emerald-300">Scenario Complete</span>
            </div>
            <div className="grid grid-cols-3 gap-2">
              <SummaryMetric label="Detected" value={String(summary.detectedCount)} color="text-amber-400" />
              <SummaryMetric label="Actions Taken" value={String(summary.actionsCount)} color="text-teal-400" />
              <SummaryMetric label="Auto-Resolved" value={String(summary.autoResolvedCount)} color="text-emerald-400" />
            </div>
            <p className="text-[9px] text-muted-foreground flex items-center gap-1">
              <ChevronRight className="h-3 w-3 text-emerald-400/60" />
              {summary.autoResolvedCount > 0
                ? `${summary.autoResolvedCount} of ${summary.detectedCount} issues closed automatically — zero operator clicks needed`
                : "Issues detected — run a CDR batch with higher risk data to see auto-resolution"}
            </p>
          </div>
        )}
      </div>
    </div>
  );
}

function SummaryMetric({ label, value, color }: { label: string; value: string; color: string }) {
  return (
    <div className="rounded-lg bg-black/20 p-2 text-center">
      <p className={`text-base font-bold ${color}`}>{value}</p>
      <p className="text-[9px] text-muted-foreground mt-0.5">{label}</p>
    </div>
  );
}
