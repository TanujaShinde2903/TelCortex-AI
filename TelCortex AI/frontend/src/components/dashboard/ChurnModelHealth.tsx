"use client";

import { useState, useCallback, useEffect, useRef } from "react";
import {
  Brain, RefreshCw, CheckCircle2, AlertTriangle, Loader2,
  BarChart3, Target, Zap, Clock, X, Info, GitBranch,
  Activity, TrendingUp,
} from "lucide-react";
import {
  BarChart, Bar, XAxis, YAxis, Tooltip,
  ResponsiveContainer, Cell,
} from "recharts";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useApi } from "@/hooks/useApi";
import { useOperatorContext } from "@/contexts/OperatorContext";
import { apiFetch } from "@/lib/utils";
import type { ModelMetrics } from "@/lib/churn-types";
import { METRIC_GRADE } from "@/lib/churn-types";

// --------------------------------------------------------------------------- //
// Metric explanation builder                                          //
// --------------------------------------------------------------------------- //

interface MetricExplanation { what: string; why: string; tip: string }

function buildExplanation(label: string, value: number | null, m: ModelMetrics): MetricExplanation {
  const pct     = value !== null ? `${(value * 100).toFixed(1)}%` : "-";
  const samples = m.training_samples ?? "-";
  const precPct = m.precision !== null ? `${(m.precision * 100).toFixed(1)}%` : "-";
  const recPct  = m.recall    !== null ? `${(m.recall    * 100).toFixed(1)}%` : "-";

  switch (label) {
    case "Accuracy": return {
      what: `${pct} of all test subscribers were correctly classified.`,
      why: value !== null && value >= 0.8 ? "Strong -  the model labels most subscribers correctly."
         : value !== null && value >= 0.65 ? `Moderate. With ${samples} samples and class imbalance, check AUC-ROC for a fuller picture.`
         : `Low. Limited or noisy training data (${samples} samples). More CDR history will help.`,
      tip: "Upload more CDR records or run live-stream, then retrain.",
    };
    case "Precision": return {
      what: `Of all flagged churners, ${pct} actually churned.`,
      why: value !== null && value < 0.6
        ? `${(100 - (value ?? 0) * 100).toFixed(0)}% of churn alerts are false positives -  common with small datasets (${samples} samples).`
        : "Precision looks healthy -  most churn alerts are genuine.",
      tip: "Raise the classification threshold to trade recall for fewer false positives.",
    };
    case "Recall": return {
      what: `The model caught ${pct} of all actual churners.`,
      why: value === 1.0 ? "Perfect recall -  no churner was missed. The highest priority for churn models."
         : value !== null && value >= 0.8 ? "High recall -  most churners are caught."
         : "Low recall -  churners are being missed.",
      tip: "Lower the classification threshold to catch more churners.",
    };
    case "F1 Score": return {
      what: `F1 = ${pct} -  harmonic mean of Precision (${precPct}) and Recall (${recPct}).`,
      why: value !== null && value >= 0.8 ? "Strong balance between catching churners and avoiding false alarms."
         : value !== null && value >= 0.6 ? "Acceptable. Model leans toward high recall at the cost of some false alarms -  usually the right trade-off."
         : "Low. More training data and feature diversity will lift both metrics.",
      tip: "F1 improves naturally as training data grows.",
    };
    case "AUC-ROC": return {
      what: `${pct} AUC: the model correctly ranks a random churner above a non-churner ${pct} of the time. Random = 50%.`,
      why: value !== null && value >= 0.9 ? "Excellent -  model clearly separates churners from retained subscribers."
         : value !== null && value >= 0.75 ? "Good -  above the 0.75 production-ready threshold."
         : "Below the 0.75 production threshold. More data diversity needed.",
      tip: "AUC improves most with longer CDR history per subscriber.",
    };
    default: return { what: `Value: ${pct}`, why: "", tip: "" };
  }
}

// --------------------------------------------------------------------------- //
// Sub-components                                                      //
// --------------------------------------------------------------------------- //

function AlgorithmBadge({ algorithm }: { algorithm: string }) {
  const map: Record<string, string> = {
    xgboost:       "bg-orange-500/20 text-orange-400 border-orange-500/30",
    lightgbm:      "bg-lime-500/20 text-lime-400 border-lime-500/30",
    random_forest: "bg-teal-500/20 text-teal-400 border-teal-500/30",
  };
  return (
    <span className={`text-xs px-2.5 py-1 rounded-full border font-medium ${map[algorithm] ?? "bg-white/10 text-foreground border-white/20"}`}>
      {algorithm.replace(/_/g, " ")}
    </span>
  );
}

function AccuracyBadge({ value, label }: { value: number | null; label: string }) {
  const grade = METRIC_GRADE(value);
  const pct = value !== null ? `${(value * 100).toFixed(1)}%` : "-";
  const bg =
    value === null ? "bg-white/5 border-white/10" :
    value >= 0.8   ? "bg-emerald-500/10 border-emerald-500/25" :
    value >= 0.65  ? "bg-yellow-500/10 border-yellow-500/25"  :
                     "bg-red-500/10 border-red-500/25";
  return (
    <div className={`flex flex-col items-center px-4 py-2.5 rounded-xl border ${bg}`}>
      <span className={`text-xl font-bold tabular-nums ${grade}`}>{pct}</span>
      <span className="text-[10px] text-muted-foreground mt-0.5">{label}</span>
    </div>
  );
}

function MetricChip({
  label, value, icon: Icon, active, onClick,
}: {
  label: string; value: number | null; icon: React.ElementType;
  active: boolean; onClick: () => void;
}) {
  const grade = METRIC_GRADE(value);
  const display = value !== null ? `${(value * 100).toFixed(1)}%` : "-";
  return (
    <button
      onClick={onClick}
      title={`Click for an explanation of ${label}`}
      className={`flex flex-col items-center gap-1 p-2.5 rounded-xl border min-w-[68px] transition-all
        ${active ? "bg-white/15 border-violet-400/40 ring-1 ring-violet-400/30"
                 : "bg-white/5 border-white/10 hover:bg-white/10 hover:border-white/20"}`}
    >
      <Icon className={`h-3.5 w-3.5 ${grade}`} />
      <span className={`text-sm font-semibold tabular-nums ${grade}`}>{display}</span>
      <span className="text-[10px] text-muted-foreground">{label}</span>
    </button>
  );
}

// --------------------------------------------------------------------------- //

const FEAT_LABELS: Record<string, string> = {
  risk_score_avg:           "Risk Score Avg",
  avg_quality_score:        "Call Quality",
  dropped_call_ratio:       "Drop Call Ratio",
  days_since_last_activity: "Days Inactive",
  recharge_delay_days:      "Recharge Delay",
  usage_trend_30d:          "Usage Trend 30d",
  data_usage_trend_30d:     "Data Trend 30d",
  complaint_count_30d:      "Complaints 30d",
  avg_billing_amount:       "Avg Billing",
  arpu:                     "ARPU",
  total_calls:              "Total Calls",
  total_sms:                "Total SMS",
  avg_signal_strength:      "Signal Strength",
  anomaly_count:            "Anomaly Count",
  call_drop_trend_7d:       "Drop Trend 7d",
  quality_trend_slope:      "Quality Trend",
  signal_trend_slope:       "Signal Trend",
  recent_churn_risk_avg_7d: "Churn Risk 7d",
  recent_qos_risk_avg_7d:   "QoS Risk 7d",
};

function FeatureImportanceChart({ importances }: { importances: Record<string, number> }) {
  const data = Object.entries(importances)
    .sort((a, b) => b[1] - a[1])
    .slice(0, 8)
    .map(([key, val]) => ({
      feature: FEAT_LABELS[key] ?? key.replace(/_/g, " "),
      importance: parseFloat((val * 100).toFixed(2)),
      raw: key,
    }));

  const maxVal = Math.max(...data.map(d => d.importance));

  const colors = ["#8b5cf6", "#7c3aed", "#6d28d9", "#5b21b6", "#7c3aed", "#8b5cf6", "#a78bfa", "#c4b5fd"];

  return (
    <div className="space-y-2">
      <p className="text-xs font-medium text-muted-foreground flex items-center gap-1.5">
        <TrendingUp className="h-3 w-3" /> Top Feature Importances
      </p>
      <ResponsiveContainer width="100%" height={180}>
        <BarChart data={data} layout="vertical" margin={{ left: 0, right: 8, top: 0, bottom: 0 }}>
          <XAxis
            type="number" domain={[0, maxVal * 1.1]}
            tick={{ fontSize: 9, fill: "hsl(215, 20%, 55%)" }}
            tickFormatter={v => `${v.toFixed(0)}%`}
          />
          <YAxis
            type="category" dataKey="feature" width={100}
            tick={{ fontSize: 9, fill: "hsl(215, 20%, 65%)" }}
          />
          <Tooltip
            content={({ active, payload }) => {
              if (!active || !payload?.length) return null;
              return (
                <div className="glass rounded-lg px-3 py-2 text-xs border border-border/50">
                  <p className="font-medium text-foreground">{payload[0].payload.feature}</p>
                  <p className="text-violet-400">{payload[0].value?.toFixed(2)}% relative importance</p>
                </div>
              );
            }}
          />
          <Bar dataKey="importance" radius={[0, 3, 3, 0]}>
            {data.map((_, i) => (
              <Cell key={i} fill={colors[i % colors.length]} opacity={0.85 - i * 0.04} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

// --------------------------------------------------------------------------- //

function ConfusionMatrix({ matrix }: { matrix: number[][] }) {
  const [[tn, fp], [fn, tp]] = matrix;
  const total = tn + fp + fn + tp;
  const cells = [
    { label: "True Neg", value: tn, color: "text-emerald-400", bg: "bg-emerald-500/10 border-emerald-500/20", desc: "Correctly identified as not churning" },
    { label: "False Pos", value: fp, color: "text-amber-400",   bg: "bg-amber-500/10 border-amber-500/20",   desc: "Incorrectly flagged as churning" },
    { label: "False Neg", value: fn, color: "text-red-400",     bg: "bg-red-500/10 border-red-500/20",       desc: "Missed churners" },
    { label: "True Pos",  value: tp, color: "text-emerald-400", bg: "bg-emerald-500/10 border-emerald-500/20", desc: "Correctly caught churners" },
  ];
  return (
    <div className="space-y-2">
      <p className="text-xs font-medium text-muted-foreground flex items-center gap-1.5">
        <Activity className="h-3 w-3" /> Confusion Matrix
        <span className="text-muted-foreground/50">· test set ({total} samples)</span>
      </p>
      <div className="grid grid-cols-2 gap-1.5">
        {cells.map(c => (
          <div key={c.label} className={`rounded-lg border p-2 text-center ${c.bg}`} title={c.desc}>
            <div className={`text-lg font-bold tabular-nums ${c.color}`}>{c.value}</div>
            <div className="text-[10px] text-muted-foreground">{c.label}</div>
            <div className="text-[9px] text-muted-foreground/50">
              {total > 0 ? `${(c.value / total * 100).toFixed(0)}%` : "0%"}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

// --------------------------------------------------------------------------- //
// Main component                                                      //
// --------------------------------------------------------------------------- //

interface ChurnModelHealthProps { refreshKey?: number }

export default function ChurnModelHealth({ refreshKey }: ChurnModelHealthProps) {
  const { operatorId } = useOperatorContext();
  const [retraining, setRetraining]   = useState(false);
  const [retrainMsg, setRetrainMsg]   = useState<string | null>(null);
  const [activeMetric, setActiveMetric] = useState<string | null>(null);
  const [showDetails, setShowDetails] = useState(false);

  const { data, loading, error, execute } = useApi<ModelMetrics>();
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const load = useCallback(() => {
    execute(`/api/churn/model/metrics?operator_id=${operatorId}`);
  }, [operatorId, execute]);

  useEffect(() => { load(); }, [load, refreshKey]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (data && pollRef.current) {
      clearInterval(pollRef.current);
      pollRef.current = null;
      setRetrainMsg(null);
    }
    setActiveMetric(null);
  }, [data]);

  useEffect(() => () => { if (pollRef.current) clearInterval(pollRef.current); }, []);

  const metrics = data ?? null;

  const handleRetrain = async () => {
    if (pollRef.current) { clearInterval(pollRef.current); pollRef.current = null; }
    setRetraining(true);
    setRetrainMsg(null);
    setActiveMetric(null);
    try {
      await apiFetch<{ status: string; message: string }>(
        `/api/churn/retrain?operator_id=${operatorId}`,
        { method: "POST", body: JSON.stringify({ algorithm: "xgboost" }) }
      );
      setRetrainMsg("Training in progress - results will appear automatically.");
      let attempts = 0;
      pollRef.current = setInterval(() => {
        attempts += 1;
        load();
        if (attempts >= 10 && pollRef.current) {
          clearInterval(pollRef.current);
          pollRef.current = null;
          setRetrainMsg("Training may have failed -  no subscriber data found. Generate Demo Data or upload a CSV, then try again.");
        }
      }, 4000);
    } catch (e: unknown) {
      setRetrainMsg((e as Error).message ?? "Retrain failed");
    } finally {
      setRetraining(false);
    }
  };

  const chips = [
    { label: "Accuracy",  value: metrics?.accuracy  ?? null, icon: BarChart3 },
    { label: "Precision", value: metrics?.precision ?? null, icon: Target    },
    { label: "Recall",    value: metrics?.recall    ?? null, icon: Target    },
    { label: "F1 Score",  value: metrics?.f1        ?? null, icon: BarChart3 },
    { label: "AUC-ROC",   value: metrics?.roc_auc   ?? null, icon: Zap       },
  ];

  const explanation = activeMetric && metrics
    ? buildExplanation(activeMetric, chips.find(c => c.label === activeMetric)?.value ?? null, metrics)
    : null;

  const featureData = metrics?.feature_importances
    ? Object.keys(metrics.feature_importances).length > 0 ? metrics.feature_importances : null
    : null;

  const hasConfusionMatrix =
    metrics?.confusion_matrix &&
    Array.isArray(metrics.confusion_matrix) &&
    metrics.confusion_matrix.length === 2;

  const isProduction = metrics != null && metrics.roc_auc != null && metrics.roc_auc >= 0.75;

  return (
    <Card className="glass border-white/10">
      <CardHeader className="pb-3">
        <div className="flex items-center justify-between gap-3">
          <CardTitle className="text-sm flex items-center gap-2">
            <Brain className="h-4 w-4 text-violet-400" />
            Churn Model Health
          </CardTitle>
          <div className="flex items-center gap-2">
            <button onClick={() => load()} className="p-1.5 rounded-lg hover:bg-white/10 transition-colors" title="Refresh metrics">
              <RefreshCw className={`h-3.5 w-3.5 text-muted-foreground ${loading ? "animate-spin" : ""}`} />
            </button>
            <button
              onClick={handleRetrain} disabled={retraining}
              className="flex items-center gap-1.5 px-3 py-1.5 text-xs rounded-lg bg-violet-500/20 text-violet-400 border border-violet-500/30 hover:bg-violet-500/30 transition-colors disabled:opacity-50"
            >
              {retraining ? <Loader2 className="h-3 w-3 animate-spin" /> : <Zap className="h-3 w-3" />}
              {retraining ? "Training..." : "Retrain"}
            </button>
          </div>
        </div>
        {retrainMsg && <p className="text-xs text-violet-400 mt-1">{retrainMsg}</p>}
      </CardHeader>

      <CardContent>
        {loading && !metrics ? (
          <div className="space-y-3">
            <Skeleton className="h-10 w-64 rounded-xl" />
            <div className="flex gap-2">
              {[...Array(5)].map((_, i) => <Skeleton key={i} className="h-16 w-20 rounded-xl" />)}
            </div>
            <Skeleton className="h-40 w-full rounded-xl" />
          </div>
        ) : error || !metrics ? (
          <div className="flex flex-col items-center justify-center py-8 gap-3 text-center">
            <Brain className="h-8 w-8 text-muted-foreground opacity-30" />
            <div>
              <p className="text-sm text-muted-foreground">No model trained yet</p>
              <p className="text-xs text-muted-foreground opacity-70 mt-1">
                Click <span className="text-violet-400">Retrain</span> to train the XGBoost churn model
              </p>
            </div>
          </div>
        ) : (
          <div className="space-y-5">

            {/* Row 1: version + badges */}
            <div className="flex items-center gap-3 flex-wrap">
              <AlgorithmBadge algorithm={metrics.algorithm} />
              <span className="flex items-center gap-1 text-xs text-muted-foreground font-mono">
                <GitBranch className="h-3 w-3" />
                {metrics.model_version}
              </span>
              {metrics.trained_at && (
                <span className="flex items-center gap-1 text-xs text-muted-foreground">
                  <Clock className="h-3 w-3" />
                  {new Date(metrics.trained_at).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" })}
                  &nbsp;·&nbsp;
                  {new Date(metrics.trained_at).toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" })}
                </span>
              )}
              {isProduction ? (
                <span className="flex items-center gap-1 text-xs text-emerald-400 ml-auto">
                  <CheckCircle2 className="h-3 w-3" /> Production ready
                </span>
              ) : (
                <span className="flex items-center gap-1 text-xs text-yellow-400 ml-auto">
                  <AlertTriangle className="h-3 w-3" /> AUC below 0.75
                </span>
              )}
            </div>

            {/* Row 2: prominent AUC + Accuracy badges */}
            <div className="flex gap-3 flex-wrap">
              <AccuracyBadge value={metrics.roc_auc}  label="AUC-ROC" />
              <AccuracyBadge value={metrics.accuracy}  label="Accuracy" />
              <AccuracyBadge value={metrics.f1}        label="F1 Score" />
              {metrics.optimal_threshold !== null && (
                <div className="flex flex-col items-center px-4 py-2.5 rounded-xl border bg-white/5 border-white/10">
                  <span className="text-xl font-bold tabular-nums text-violet-400">
                    {(metrics.optimal_threshold * 100).toFixed(0)}%
                  </span>
                  <span className="text-[10px] text-muted-foreground mt-0.5">Threshold</span>
                </div>
              )}
              {metrics.training_samples !== null && (
                <div className="flex flex-col items-center px-4 py-2.5 rounded-xl border bg-white/5 border-white/10">
                  <span className="text-xl font-bold tabular-nums text-foreground">
                    {metrics.training_samples.toLocaleString()}
                  </span>
                  <span className="text-[10px] text-muted-foreground mt-0.5">Samples</span>
                </div>
              )}
            </div>

            {/* Row 3: metric chips */}
            <div>
              <div className="flex gap-2 flex-wrap">
                {chips.map(({ label, value, icon }) => (
                  <MetricChip
                    key={label} label={label} value={value} icon={icon}
                    active={activeMetric === label}
                    onClick={() => setActiveMetric(p => p === label ? null : label)}
                  />
                ))}
              </div>
              <p className="text-[10px] text-muted-foreground/50 mt-1.5 flex items-center gap-1">
                <Info className="h-2.5 w-2.5" /> Click a metric for an explanation
              </p>
            </div>

            {/* Explanation panel */}
            {explanation && activeMetric && (
              <div className="rounded-xl border border-violet-500/25 bg-violet-500/5 p-3 space-y-2 text-xs">
                <div className="flex items-start justify-between gap-2">
                  <span className="font-semibold text-violet-300">{activeMetric}</span>
                  <button onClick={() => setActiveMetric(null)} className="text-muted-foreground hover:text-foreground transition-colors shrink-0">
                    <X className="h-3 w-3" />
                  </button>
                </div>
                <p className="text-foreground/90 leading-relaxed">{explanation.what}</p>
                {explanation.why && <p className="text-muted-foreground leading-relaxed">{explanation.why}</p>}
                {explanation.tip && (
                  <p className="text-violet-400/80 leading-relaxed">
                    <span className="font-medium text-violet-400">Tip: </span>{explanation.tip}
                  </p>
                )}
              </div>
            )}

            {/* CV metrics */}
            {(metrics.cv_roc_auc_mean !== null || metrics.cv_f1_mean !== null) && (
              <div className="rounded-xl border border-white/10 bg-white/3 p-3 grid grid-cols-2 gap-3 text-xs">
                <div>
                  <p className="text-muted-foreground mb-0.5">CV AUC-ROC</p>
                  <p className="font-semibold text-foreground tabular-nums">
                    {metrics.cv_roc_auc_mean !== null ? (metrics.cv_roc_auc_mean * 100).toFixed(1) : "-"}%
                    <span className="text-muted-foreground font-normal ml-1">
                      ± {metrics.cv_roc_auc_std !== null ? (metrics.cv_roc_auc_std * 100).toFixed(1) : "-"}%
                    </span>
                  </p>
                  <p className="text-[10px] text-muted-foreground/60">5-fold cross-validation</p>
                </div>
                <div>
                  <p className="text-muted-foreground mb-0.5">CV F1</p>
                  <p className="font-semibold text-foreground tabular-nums">
                    {metrics.cv_f1_mean !== null ? (metrics.cv_f1_mean * 100).toFixed(1) : "-"}%
                    <span className="text-muted-foreground font-normal ml-1">
                      ± {metrics.cv_f1_std !== null ? (metrics.cv_f1_std * 100).toFixed(1) : "-"}%
                    </span>
                  </p>
                  <p className="text-[10px] text-muted-foreground/60">Generalisation estimate</p>
                </div>
              </div>
            )}

            {/* Toggle for feature importance + confusion matrix */}
            {(featureData || hasConfusionMatrix) && (
              <button
                onClick={() => setShowDetails(p => !p)}
                className="flex items-center gap-1.5 text-xs text-muted-foreground hover:text-foreground transition-colors"
              >
                <Activity className="h-3 w-3" />
                {showDetails ? "Hide" : "Show"} feature importance &amp; confusion matrix
              </button>
            )}

            {showDetails && (
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 border-t border-white/8 pt-4">
                {featureData && <FeatureImportanceChart importances={featureData} />}
                {hasConfusionMatrix && (
                  <ConfusionMatrix matrix={metrics.confusion_matrix as number[][]} />
                )}
              </div>
            )}

            {/* Notes */}
            {metrics.notes && (
              <p className="text-[11px] text-muted-foreground/70 italic leading-relaxed border-t border-white/8 pt-3">
                {metrics.notes}
              </p>
            )}

          </div>
        )}
      </CardContent>
    </Card>
  );
}
