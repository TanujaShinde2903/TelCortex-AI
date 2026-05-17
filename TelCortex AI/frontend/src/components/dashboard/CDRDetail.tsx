"use client";

import { useEffect, useState } from "react";
import { FileText, Loader2, Shield, Wifi, DollarSign, Activity, UserMinus } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import SlideOver from "@/components/ui/slide-over";
import { API_URL, formatRiskScore } from "@/lib/utils";

interface CDRData {
  id: number;
  caller_number: string;
  callee_number: string;
  call_type: string;
  duration_seconds: number;
  start_time: string;
  end_time: string | null;
  cell_tower_id: string;
  signal_strength: number;
  call_quality_score: number;
  data_usage_mb: number;
  billing_amount: number;
  is_international: boolean;
  status: string;
  imsi: string | null;
  imei: string | null;
  batch_id: string | null;
}

interface AgentResultItem {
  id: number;
  agent_type: string;
  status: string;
  risk_score: number;
  confidence: number;
  findings: string[];
  recommendations: string[];
  processing_time_ms: number;
}

const agentIcons: Record<string, React.ElementType> = {
  fraud_detection: Shield,
  network_anomaly: Wifi,
  revenue_leakage: DollarSign,
  qos_monitor: Activity,
  churn_prediction: UserMinus,
};

const agentLabels: Record<string, string> = {
  fraud_detection: "Fraud",
  network_anomaly: "Network",
  revenue_leakage: "Revenue",
  qos_monitor: "QoS",
  churn_prediction: "Churn",
};

interface CDRDetailProps {
  cdrId: number | null;
  open: boolean;
  onClose: () => void;
}

export default function CDRDetail({ cdrId, open, onClose }: CDRDetailProps) {
  const [cdr, setCdr] = useState<CDRData | null>(null);
  const [results, setResults] = useState<AgentResultItem[]>([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!cdrId || !open) { setCdr(null); setResults([]); return; }
    setLoading(true);
    Promise.all([
      fetch(`${API_URL}/api/cdr/records/${cdrId}`).then(r => r.json()).catch(() => null),
      fetch(`${API_URL}/api/agents/results?per_page=10&cdr_id=${cdrId}`).then(r => r.json()).catch(() => null),
    ]).then(([cdrRes, agentRes]) => {
      setCdr(cdrRes?.data ?? null);
      const items = agentRes?.data?.items ?? agentRes?.data ?? [];
      setResults(Array.isArray(items) ? items : []);
    }).finally(() => setLoading(false));
  }, [cdrId, open]);

  return (
    <SlideOver open={open} onClose={onClose} title={`CDR Record #${cdrId || ""}`}>
      {loading ? (
        <div className="flex items-center justify-center py-12 text-muted-foreground text-xs gap-2">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading...
        </div>
      ) : !cdr ? (
        <div className="flex flex-col items-center justify-center py-12 text-muted-foreground">
          <FileText className="h-8 w-8 mb-2 opacity-30" />
          <p className="text-sm">CDR record not found</p>
        </div>
      ) : (
        <div className="space-y-5">
          {/* CDR Fields */}
          <div className="space-y-1.5">
            <h5 className="text-[11px] font-semibold text-muted-foreground uppercase tracking-wider">Record Details</h5>
            <div className="grid grid-cols-2 gap-x-4 gap-y-2 text-xs rounded-lg bg-muted/30 p-3">
              <F label="Caller" value={cdr.caller_number} />
              <F label="Callee" value={cdr.callee_number} />
              <F label="Type" value={cdr.call_type} />
              <F label="Status" value={cdr.status} />
              <F label="Duration" value={`${cdr.duration_seconds}s`} />
              <F label="Tower" value={cdr.cell_tower_id} />
              <F label="Signal" value={`${cdr.signal_strength} dBm`} />
              <F label="Quality" value={`${cdr.call_quality_score}/5`} />
              <F label="Billing" value={`$${cdr.billing_amount}`} />
              <F label="Data Usage" value={`${cdr.data_usage_mb} MB`} />
              <F label="International" value={cdr.is_international ? "Yes" : "No"} />
              <F label="Start Time" value={cdr.start_time ? new Date(cdr.start_time).toLocaleString() : "—"} />
              {cdr.imsi && <F label="IMSI" value={cdr.imsi} />}
              {cdr.imei && <F label="IMEI" value={cdr.imei} />}
            </div>
          </div>

          {/* Agent Results */}
          <div className="space-y-1.5">
            <h5 className="text-[11px] font-semibold text-muted-foreground uppercase tracking-wider">
              Agent Analysis {results.length > 0 && `(${results.length})`}
            </h5>
            {results.length === 0 ? (
              <p className="text-xs text-muted-foreground">No agent results found for this CDR</p>
            ) : (
              <div className="space-y-2">
                {results.map((r) => {
                  const Icon = agentIcons[r.agent_type] || Activity;
                  const rl = formatRiskScore(r.risk_score);
                  return (
                    <div key={r.id} className="rounded-lg border border-border/30 bg-muted/20 p-3 space-y-2">
                      <div className="flex items-center justify-between">
                        <div className="flex items-center gap-2">
                          <Icon className="h-3.5 w-3.5 text-muted-foreground" />
                          <span className="text-xs font-medium">{agentLabels[r.agent_type] || r.agent_type}</span>
                        </div>
                        <div className="flex items-center gap-2">
                          <span className={`text-xs font-bold ${rl.color}`}>{r.risk_score}</span>
                          <Badge className={`text-[9px] px-1.5 py-0 ${
                            r.risk_score >= 50 ? "bg-red-500/20 text-red-300" : r.risk_score >= 25 ? "bg-yellow-500/20 text-yellow-300" : "bg-emerald-500/20 text-emerald-300"
                          }`}>
                            {rl.label}
                          </Badge>
                        </div>
                      </div>
                      {r.findings && r.findings.length > 0 && (
                        <div className="space-y-0.5">
                          {r.findings.map((f, i) => (
                            <p key={i} className="text-[11px] text-foreground/80">{f}</p>
                          ))}
                        </div>
                      )}
                      {r.recommendations && r.recommendations.length > 0 && (
                        <div className="space-y-0.5 pt-1 border-t border-border/20">
                          {r.recommendations.map((rec, i) => (
                            <p key={i} className="text-[10px] text-muted-foreground">→ {rec}</p>
                          ))}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>
      )}
    </SlideOver>
  );
}

function F({ label, value }: { label: string; value: string }) {
  return (
    <>
      <span className="text-muted-foreground">{label}</span>
      <span className="font-medium text-foreground text-right truncate">{value}</span>
    </>
  );
}
