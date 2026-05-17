"use client";

import { Shield, Wifi, DollarSign, Activity, CheckCircle2, XCircle, Loader2, Radio, UserMinus, Link2, TrendingUp } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ScrollArea } from "@/components/ui/scroll-area";
import type { AgentEvent } from "@/hooks/useSocket";

const agentIcons: Record<string, React.ElementType> = {
  fraud_detection: Shield,
  network_anomaly: Wifi,
  revenue_leakage: DollarSign,
  qos_monitor: Activity,
  churn_prediction: UserMinus,
  correlation_engine: Link2,
  timeseries_analyzer: TrendingUp,
};

const agentColors: Record<string, string> = {
  fraud_detection: "text-red-400",
  network_anomaly: "text-amber-400",
  revenue_leakage: "text-emerald-400",
  qos_monitor: "text-violet-400",
  churn_prediction: "text-rose-400",
  correlation_engine: "text-purple-400",
  timeseries_analyzer: "text-orange-400",
};

const agentLabels: Record<string, string> = {
  fraud_detection: "Fraud",
  network_anomaly: "Network",
  revenue_leakage: "Revenue",
  qos_monitor: "QoS",
  churn_prediction: "Churn",
  correlation_engine: "Correlation",
  timeseries_analyzer: "Trends",
};

function riskLabel(score: number): { text: string; color: string } {
  if (score >= 75) return { text: "Critical", color: "text-red-400" };
  if (score >= 50) return { text: "High", color: "text-orange-400" };
  if (score >= 25) return { text: "Medium", color: "text-yellow-400" };
  if (score > 0) return { text: "Low", color: "text-green-400" };
  return { text: "Clear", color: "text-green-400" };
}

function eventIcon(event: AgentEvent) {
  const score = event.risk_score ?? 0;
  if (event.type === "agent_error") return <XCircle className="h-3 w-3 text-red-400" />;
  if (event.type === "agent_started") return <Loader2 className="h-3 w-3 text-primary animate-spin" />;
  if (event.type === "processing_started") return <Radio className="h-3 w-3 text-primary" />;
  if (score >= 50) return <XCircle className="h-3 w-3 text-red-400" />;
  if (score >= 25) return <CheckCircle2 className="h-3 w-3 text-yellow-400" />;
  return <CheckCircle2 className="h-3 w-3 text-green-400" />;
}

function eventMessage(event: AgentEvent): string {
  const agent = event.agent_type ? agentLabels[event.agent_type] || event.agent_type : "";
  const score = event.risk_score ?? 0;
  const rl = riskLabel(score);
  const findings = event.findings_count ?? 0;

  // Multi-CDR velocity findings (SIM-box, Wangiri, IMEI sharing patterns across many CDRs)
  if (event.engine === "velocity" && event.type === "agent_completed") {
    return `Fraud Velocity — ${findings} cross-CDR pattern${findings !== 1 ? "s" : ""} detected (SIM-box / Wangiri / IMEI sharing)`;
  }

  switch (event.type) {
    case "processing_started":
      return `Record #${event.cdr_id} — entered analysis pipeline`;
    case "agent_started":
      return `${agent} agent — scanning record #${event.cdr_id}`;
    case "agent_completed": {
      if (score === 0) return `${agent} — All clear, no issues found`;
      if (score >= 50) return `${agent} — ${rl.text} risk detected! ${findings} issue${findings !== 1 ? "s" : ""} found`;
      return `${agent} — ${rl.text} risk (score: ${score}), ${findings} finding${findings !== 1 ? "s" : ""}`;
    }
    case "agent_error":
      return `${agent} — Analysis failed on record #${event.cdr_id}`;
    case "processing_completed":
      return `Record #${event.cdr_id} — all ${event.agent_count} agents finished`;
    default:
      return event.type;
  }
}

function riskDot(score?: number) {
  if (score === undefined) return null;
  let color = "bg-green-400";
  if (score >= 75) color = "bg-red-400";
  else if (score >= 50) color = "bg-orange-400";
  else if (score >= 25) color = "bg-yellow-400";
  return <span className={`inline-block w-1.5 h-1.5 rounded-full ${color}`} />;
}

interface LiveActivityFeedProps {
  events: AgentEvent[];
}

export default function LiveActivityFeed({ events }: LiveActivityFeedProps) {
  return (
    <Card className="glass h-full flex flex-col">
      <CardHeader className="pb-3">
        <div className="flex items-center justify-between">
          <CardTitle className="text-sm font-medium flex items-center gap-2">
            <Radio className="h-4 w-4 text-teal-400" />
            Live Activity
          </CardTitle>
          {events.length > 0 && (
            <span className="text-[10px] text-muted-foreground">{events.length} events</span>
          )}
        </div>
      </CardHeader>

      <CardContent className="flex-1 min-h-0">
        {events.length === 0 ? (
          <div className="flex flex-col items-center justify-center h-48 text-muted-foreground">
            <Radio className="h-10 w-10 mb-3 opacity-20" />
            <p className="text-sm">Waiting for events...</p>
            <p className="text-xs mt-1">Generate demo data to see live processing</p>
          </div>
        ) : (
          <ScrollArea className="h-80">
            <div className="space-y-1 pr-3">
              {events.slice(0, 100).map((event, i) => {
                const Icon = event.agent_type ? agentIcons[event.agent_type] : Radio;
                const color = event.agent_type ? agentColors[event.agent_type] : "text-muted-foreground";

                return (
                  <div
                    key={`${event.timestamp}-${i}`}
                    className="flex items-start gap-2 py-1 text-xs group hover:bg-muted/30 rounded px-1.5 transition-colors"
                  >
                    <span className="text-[9px] text-muted-foreground shrink-0 w-14 text-right mt-0.5 font-mono">
                      {new Date(event.timestamp * 1000).toLocaleTimeString([], {
                        hour: "2-digit",
                        minute: "2-digit",
                        second: "2-digit",
                      })}
                    </span>
                    <div className="flex items-center gap-1 shrink-0 mt-0.5">
                      {eventIcon(event)}
                      {Icon && <Icon className={`h-3 w-3 ${color}`} />}
                    </div>
                    <span className="text-muted-foreground leading-relaxed">
                      {eventMessage(event)}
                    </span>
                    {event.risk_score !== undefined && event.type === "agent_completed" && (
                      <span className="ml-auto shrink-0">{riskDot(event.risk_score)}</span>
                    )}
                  </div>
                );
              })}
            </div>
          </ScrollArea>
        )}
      </CardContent>
    </Card>
  );
}
