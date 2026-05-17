"use client";

import { useEffect, useState } from "react";
import {
  Shield, Wifi, DollarSign, Activity, UserMinus, Link2, TrendingUp,
  AlertTriangle, Clock, ThumbsUp, ThumbsDown, CheckCircle2, Loader2,
  Zap, Wrench, Ban, RefreshCw, ChevronRight, Users, Sparkles, ChevronDown, ChevronUp,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { severityColor, API_URL } from "@/lib/utils";
import SlideOver from "@/components/ui/slide-over";
import { toast } from "sonner";
import RemediationActions from "@/components/dashboard/RemediationActions";

interface AlertData {
  id: number;
  agent_type: string;
  severity: string;
  title: string;
  description: string;
  cdr_id: number;
  is_resolved: boolean;
  created_at: string;
  resolved_at?: string | null;
  auto_resolved?: boolean;
  resolution_note?: string | null;
  feedback?: string | null;
  feedback_by?: string | null;
  feedback_at?: string | null;
  metadata?: Record<string, unknown>;
}

interface ActionHistory {
  id: number;
  action_type: string;
  status: string;
  auto_approved: boolean;
  executed_at?: string | null;
  created_at: string;
  details?: Record<string, unknown>;
}

interface CDRData {
  id: number;
  caller_number: string;
  callee_number: string;
  call_type: string;
  duration_seconds: number;
  cell_tower_id: string;
  signal_strength: number;
  call_quality_score: number;
  billing_amount: number;
  is_international: boolean;
  status: string;
  start_time: string;
  [key: string]: unknown;
}

const agentIcons: Record<string, React.ElementType> = {
  fraud_detection: Shield,
  network_anomaly: Wifi,
  revenue_leakage: DollarSign,
  qos_monitor: Activity,
  churn_prediction: UserMinus,
  correlation_engine: Link2,
  timeseries_analyzer: TrendingUp,
};

const agentLabels: Record<string, string> = {
  fraud_detection: "Fraud Detection",
  network_anomaly: "Network Anomaly",
  revenue_leakage: "Revenue Leakage",
  qos_monitor: "QoS Monitor",
  churn_prediction: "Churn Prediction",
  correlation_engine: "Correlation Engine",
  timeseries_analyzer: "Time Series",
};

interface AlertDetailProps {
  alert: AlertData | null;
  open: boolean;
  onClose: () => void;
  onUpdate?: () => void;
}

export default function AlertDetail({ alert, open, onClose, onUpdate }: AlertDetailProps) {
  const [cdr, setCdr] = useState<CDRData | null>(null);
  const [loading, setLoading] = useState(false);
  const [acting, setActing] = useState(false);
  const [actionHistory, setActionHistory] = useState<ActionHistory[]>([]);
  const [explanation, setExplanation] = useState<string | null>(null);
  const [explainLoading, setExplainLoading] = useState(false);
  const [explainEngine, setExplainEngine] = useState<string | null>(null);
  const [explainOpen, setExplainOpen] = useState(false);

  useEffect(() => {
    // Reset explanation when a different alert is opened
    setExplanation(null);
    setExplainEngine(null);
    setExplainOpen(false);
  }, [alert?.id]);

  useEffect(() => {
    if (!alert?.cdr_id || !open) { setCdr(null); return; }
    setLoading(true);
    fetch(`${API_URL}/api/cdr/records/${alert.cdr_id}`)
      .then((r) => r.json())
      .then((j) => setCdr(j.data ?? null))
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [alert?.cdr_id, open]);

  useEffect(() => {
    if (!alert?.id || !open) { setActionHistory([]); return; }
    fetch(`${API_URL}/api/alerts/${alert.id}/actions`)
      .then((r) => r.json())
      .then((j) => setActionHistory(j.data?.history ?? []))
      .catch(() => {});
  }, [alert?.id, open]);

  if (!alert) return null;

  const Icon = agentIcons[alert.agent_type] || AlertTriangle;
  const descLines = alert.description?.split("\n").filter(Boolean) || [];

  const handleResolve = async () => {
    setActing(true);
    try {
      await fetch(`${API_URL}/api/alerts/${alert.id}/resolve`, { method: "POST" });
      toast.success("Alert resolved");
      onUpdate?.();
      onClose();
    } catch { toast.error("Failed to resolve"); }
    finally { setActing(false); }
  };

  const handleFeedback = async (fb: "true_positive" | "false_positive") => {
    setActing(true);
    try {
      await fetch(`${API_URL}/api/alerts/${alert.id}/feedback`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ feedback: fb }),
      });
      toast.success(fb === "true_positive" ? "Confirmed as true positive" : "Marked as false positive");
      onUpdate?.();
    } catch { toast.error("Failed to submit feedback"); }
    finally { setActing(false); }
  };

  const handleExplain = async () => {
    if (explanation) { setExplainOpen((v) => !v); return; }
    setExplainLoading(true);
    setExplainOpen(true);
    try {
      const res = await fetch(`${API_URL}/api/alerts/${alert.id}/explain`);
      const json = await res.json();
      setExplanation(json.data?.explanation ?? "No explanation available.");
      setExplainEngine(json.data?.engine ?? null);
    } catch {
      setExplanation("Could not generate explanation — check API connection.");
    } finally {
      setExplainLoading(false);
    }
  };

  return (
    <SlideOver
      open={open}
      onClose={onClose}
      title="Alert Details"
      footer={
        <div className="flex items-center gap-2">
          {!alert.is_resolved && (
            <Button size="sm" className="gap-1.5 text-xs" onClick={handleResolve} disabled={acting}>
              {acting ? <Loader2 className="h-3 w-3 animate-spin" /> : <CheckCircle2 className="h-3 w-3" />}
              Resolve
            </Button>
          )}
          {!alert.feedback && (
            <>
              <Button size="sm" variant="ghost" className="gap-1 text-xs text-emerald-400" onClick={() => handleFeedback("true_positive")} disabled={acting}>
                <ThumbsUp className="h-3 w-3" /> Confirm
              </Button>
              <Button size="sm" variant="ghost" className="gap-1 text-xs text-red-400" onClick={() => handleFeedback("false_positive")} disabled={acting}>
                <ThumbsDown className="h-3 w-3" /> Dispute
              </Button>
            </>
          )}
        </div>
      }
    >
      <div className="space-y-5">
        {/* Header */}
        <div className="space-y-3">
          <div className="flex items-start gap-3">
            <div className={`p-2 rounded-lg ${severityColor(alert.severity).split(" ").filter(c => c.startsWith("bg-")).join(" ")}`}>
              <Icon className="h-5 w-5" />
            </div>
            <div className="flex-1 min-w-0">
              <h4 className="text-sm font-semibold text-foreground">{alert.title}</h4>
              <div className="flex items-center gap-2 mt-1 flex-wrap">
                <Badge variant={alert.severity === "critical" ? "critical" : "warning"} className="text-[10px]">
                  {alert.severity}
                </Badge>
                <span className="text-[11px] text-muted-foreground">
                  {agentLabels[alert.agent_type] || alert.agent_type}
                </span>
                {alert.metadata?.estimated_loss != null && Number(alert.metadata.estimated_loss) > 0 && (
                  <span className="inline-flex items-center gap-0.5 rounded-full bg-amber-500/15 border border-amber-500/30 px-2 py-0.5 text-[10px] font-semibold text-amber-400">
                    ₹{Number(alert.metadata.estimated_loss).toLocaleString("en-IN")} at risk
                  </span>
                )}
              </div>
            </div>
          </div>

          {alert.feedback && (
            <Badge className={`text-[10px] ${
              alert.feedback === "true_positive" ? "bg-emerald-500/20 text-emerald-300" : "bg-red-500/20 text-red-300"
            }`}>
              {alert.feedback === "true_positive" ? "Confirmed True Positive" : "Disputed — False Positive"}
            </Badge>
          )}

          {/* Subscriber Impact Banner - the real-world urgency indicator */}
          {alert.metadata?.impacted_subscribers !== undefined && (
            <div className={`rounded-lg border p-3 flex items-center gap-3 ${
              Number(alert.metadata.impacted_subscribers) >= 100
                ? "bg-red-500/15 border-red-500/40"
                : Number(alert.metadata.impacted_subscribers) >= 10
                ? "bg-amber-500/15 border-amber-500/40"
                : "bg-muted/30 border-border/40"
            }`}>
              <div className={`p-2 rounded-full ${
                Number(alert.metadata.impacted_subscribers) >= 100
                  ? "bg-red-500/30 text-red-300"
                  : Number(alert.metadata.impacted_subscribers) >= 10
                  ? "bg-amber-500/30 text-amber-300"
                  : "bg-muted/50 text-muted-foreground"
              }`}>
                <Users className="h-4 w-4" />
              </div>
              <div className="flex-1 min-w-0">
                <p className="text-xs font-bold text-foreground">
                  Affecting {Number(alert.metadata.impacted_subscribers).toLocaleString()} subscriber
                  {Number(alert.metadata.impacted_subscribers) !== 1 ? "s" : ""}
                </p>
                <p className="text-[10px] text-muted-foreground">
                  {Number(alert.metadata.impacted_subscribers) >= 100
                    ? "Major incident — broad service impact, escalate immediately"
                    : Number(alert.metadata.impacted_subscribers) >= 10
                    ? "Moderate incident — multiple subscribers experiencing issues"
                    : "Localized incident — limited subscriber impact"}
                  {alert.metadata.tower_id ? ` · Tower ${String(alert.metadata.tower_id)}` : ""}
                </p>
              </div>
            </div>
          )}
        </div>

        {/* Recommended Actions (one-click remediation) */}
        <RemediationActions
          resourceType="alerts"
          resourceId={alert.id}
          onActionExecuted={() => onUpdate?.()}
          onAutoClose={onClose}
        />

        {/* Resolution Journey */}
        <ResolutionJourney
          alert={alert}
          actionHistory={actionHistory}
        />

        {/* AI Explanation */}
        <div className="space-y-1.5">
          <button
            onClick={handleExplain}
            className="w-full flex items-center justify-between rounded-lg border border-teal-500/30 bg-teal-500/10 px-3 py-2 text-xs font-semibold text-teal-400 hover:bg-teal-500/15 transition-colors"
          >
            <span className="flex items-center gap-1.5">
              {explainLoading ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Sparkles className="h-3.5 w-3.5" />
              )}
              {explanation ? "AI Explanation" : "Explain with AI"}
              {explainEngine === "rule_based" && (
                <span className="text-[9px] text-muted-foreground font-normal">(rule-based)</span>
              )}
            </span>
            {explanation && (explainOpen ? <ChevronUp className="h-3 w-3" /> : <ChevronDown className="h-3 w-3" />)}
          </button>
          {explainOpen && (
            <div className="rounded-lg bg-muted/20 border border-border/30 p-3 text-xs text-foreground/90 leading-relaxed">
              {explainLoading ? (
                <span className="text-muted-foreground">Generating explanation...</span>
              ) : (
                explanation
              )}
            </div>
          )}
        </div>

        {/* Description / Findings */}
        <div className="space-y-1.5">
          <h5 className="text-[11px] font-semibold text-muted-foreground uppercase tracking-wider">Findings</h5>
          <div className="space-y-1">
            {descLines.map((line, i) => (
              <p key={i} className="text-xs text-foreground/90 leading-relaxed">{line}</p>
            ))}
          </div>
        </div>

        {/* Metadata */}
        {alert.metadata && Object.keys(alert.metadata).length > 0 && (
          <div className="space-y-1.5">
            <h5 className="text-[11px] font-semibold text-muted-foreground uppercase tracking-wider">Metadata</h5>
            <div className="grid grid-cols-2 gap-x-4 gap-y-1.5 text-xs">
              {Object.entries(alert.metadata).map(([key, val]) => (
                <div key={key} className="flex justify-between col-span-1">
                  <span className="text-muted-foreground">{key.replace(/_/g, " ")}</span>
                  <span className="font-medium text-foreground">{String(val)}</span>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Timeline */}
        <div className="space-y-1.5">
          <h5 className="text-[11px] font-semibold text-muted-foreground uppercase tracking-wider">Timeline</h5>
          <div className="space-y-2">
            <TimelineItem icon={<Clock className="h-3 w-3" />} label="Created" time={alert.created_at} />
            {alert.feedback_at && (
              <TimelineItem icon={alert.feedback === "true_positive" ? <ThumbsUp className="h-3 w-3 text-emerald-400" /> : <ThumbsDown className="h-3 w-3 text-red-400" />} label={`Feedback: ${alert.feedback}`} time={alert.feedback_at} />
            )}
            {alert.resolved_at && (
              <TimelineItem icon={<CheckCircle2 className="h-3 w-3 text-emerald-400" />} label="Resolved" time={alert.resolved_at} />
            )}
          </div>
        </div>

        {/* Linked CDR */}
        {alert.cdr_id && (
          <div className="space-y-1.5">
            <h5 className="text-[11px] font-semibold text-muted-foreground uppercase tracking-wider">
              Linked CDR #{alert.cdr_id}
            </h5>
            {loading ? (
              <div className="flex items-center gap-2 text-xs text-muted-foreground py-2">
                <Loader2 className="h-3 w-3 animate-spin" /> Loading CDR...
              </div>
            ) : cdr ? (
              <div className="grid grid-cols-2 gap-x-4 gap-y-1.5 text-xs rounded-lg bg-muted/30 p-3">
                <Field label="Caller" value={cdr.caller_number} />
                <Field label="Callee" value={cdr.callee_number} />
                <Field label="Type" value={cdr.call_type} />
                <Field label="Duration" value={`${cdr.duration_seconds}s`} />
                <Field label="Tower" value={cdr.cell_tower_id} />
                <Field label="Signal" value={`${cdr.signal_strength} dBm`} />
                <Field label="Quality" value={`${cdr.call_quality_score}/5`} />
                <Field label="Billing" value={`$${cdr.billing_amount}`} />
                <Field label="Status" value={cdr.status} />
                <Field label="International" value={cdr.is_international ? "Yes" : "No"} />
              </div>
            ) : (
              <p className="text-xs text-muted-foreground">CDR record not found</p>
            )}
          </div>
        )}
      </div>
    </SlideOver>
  );
}

const ACTION_ICONS: Record<string, React.ElementType> = {
  block_sim: Ban,
  block_number: Ban,
  reroute_traffic: RefreshCw,
  schedule_maintenance: Wrench,
  hold_billing: Zap,
  offer_retention: Zap,
  escalate_priority: AlertTriangle,
  dispatch_field_tech: Wrench,
  audit_subscriber: Zap,
  compensate_customer: Zap,
};

const ACTION_LABELS: Record<string, string> = {
  block_sim: "SIM Blocked",
  block_number: "Number Blocked",
  reroute_traffic: "Traffic Rerouted",
  schedule_maintenance: "Maintenance Scheduled",
  hold_billing: "Billing Held",
  offer_retention: "Retention Offer Sent",
  escalate_priority: "Escalated",
  dispatch_field_tech: "Field Tech Dispatched",
  audit_subscriber: "Audit Opened",
  compensate_customer: "Credit Issued",
};

function ResolutionJourney({ alert, actionHistory }: { alert: AlertData; actionHistory: ActionHistory[] }) {
  const executedActions = actionHistory.filter((a) => a.status === "executed");

  const steps = [
    {
      key: "detected",
      icon: <AlertTriangle className="h-3 w-3 text-red-400" />,
      label: "Detected",
      sublabel: alert.agent_type.replace(/_/g, " "),
      done: true,
      time: alert.created_at,
    },
    {
      key: "analyzed",
      icon: agentIcons[alert.agent_type] ? (() => { const Icon = agentIcons[alert.agent_type]; return <Icon className="h-3 w-3 text-blue-400" />; })() : <Activity className="h-3 w-3 text-blue-400" />,
      label: "Analyzed",
      sublabel: agentLabels[alert.agent_type] || alert.agent_type,
      done: true,
      time: alert.created_at,
    },
    ...executedActions.map((action) => {
      const ActionIcon = ACTION_ICONS[action.action_type] || Zap;
      return {
        key: `action-${action.id}`,
        icon: <ActionIcon className={`h-3 w-3 ${action.auto_approved ? "text-emerald-400" : "text-amber-400"}`} />,
        label: ACTION_LABELS[action.action_type] || action.action_type.replace(/_/g, " "),
        sublabel: action.auto_approved ? "Auto-executed" : "Manual",
        done: true,
        time: action.executed_at || action.created_at,
      };
    }),
    {
      key: "resolved",
      icon: <CheckCircle2 className="h-3 w-3 text-emerald-400" />,
      label: alert.is_resolved ? "Resolved" : "Pending Resolution",
      sublabel: alert.auto_resolved ? "Auto-resolved by AI" : alert.is_resolved ? "Manually resolved" : "Awaiting action",
      done: alert.is_resolved,
      time: alert.resolved_at || null,
    },
  ];

  return (
    <div className="space-y-2">
      <h5 className="text-[11px] font-semibold text-muted-foreground uppercase tracking-wider">Resolution Journey</h5>
      <div className="rounded-lg bg-muted/20 border border-border/30 p-3">
        <div className="flex items-start gap-0">
          {steps.map((step, idx) => (
            <div key={step.key} className="flex items-start flex-1 min-w-0">
              <div className="flex flex-col items-center flex-1 min-w-0">
                <div className={`flex items-center justify-center w-6 h-6 rounded-full border ${
                  step.done
                    ? "border-emerald-500/50 bg-emerald-500/15"
                    : "border-border/50 bg-muted/30"
                }`}>
                  {step.icon}
                </div>
                <p className={`text-[9px] font-semibold mt-1 text-center leading-tight ${step.done ? "text-foreground" : "text-muted-foreground"}`}>
                  {step.label}
                </p>
                <p className="text-[8px] text-muted-foreground text-center leading-tight mt-0.5 truncate max-w-full px-1">
                  {step.sublabel}
                </p>
                {step.time && (
                  <p className="text-[7px] text-muted-foreground/60 text-center mt-0.5">
                    {new Date(step.time).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                  </p>
                )}
              </div>
              {idx < steps.length - 1 && (
                <ChevronRight className={`h-3 w-3 shrink-0 mt-1.5 ${step.done ? "text-emerald-400/60" : "text-muted-foreground/30"}`} />
              )}
            </div>
          ))}
        </div>
        {alert.resolution_note && (
          <p className="mt-2 text-[9px] text-emerald-400/80 border-t border-border/20 pt-2">
            {alert.resolution_note}
          </p>
        )}
      </div>
    </div>
  );
}

function TimelineItem({ icon, label, time }: { icon: React.ReactNode; label: string; time: string }) {
  return (
    <div className="flex items-center gap-2 text-xs">
      {icon}
      <span className="text-foreground">{label}</span>
      <span className="text-muted-foreground ml-auto">{new Date(time).toLocaleString()}</span>
    </div>
  );
}

function Field({ label, value }: { label: string; value: string }) {
  return (
    <>
      <span className="text-muted-foreground">{label}</span>
      <span className="font-medium text-foreground text-right">{value}</span>
    </>
  );
}
