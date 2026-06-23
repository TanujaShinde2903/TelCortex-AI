/**
 * prediction-types
 * ================
 * TypeScript contracts for the /api/predictions/* endpoints.
 *
 * These map directly onto the envelopes produced by the backend
 * PredictionService and ValidationService.
 */

// ---------------------------------------------------------------------------
// Primitives
// ---------------------------------------------------------------------------

export type RiskLevel = "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";

export type PredictionSource =
  | "XGBoost"
  | "Prophet"
  | "Ensemble (XGBoost + Prophet)"
  | "Rule Engine"
  | "Unavailable";

export type PredictionStatus = "ok" | "fallback" | "unavailable" | "error";

export type PredictionDomain =
  | "churn"
  | "fraud"
  | "congestion"
  | "revenue_leakage"
  | "tower_failure";

// ---------------------------------------------------------------------------
// Validation sub-object
// ---------------------------------------------------------------------------

export interface PredictionValidation {
  /** Whether the prediction passed all five validation checks. */
  validated:  boolean;
  /** Adjusted confidence after validation penalties [0-100]. */
  confidence: number;
  warnings?:  string[];
  errors?:    string[];
}

// ---------------------------------------------------------------------------
// SHAP explainability types
// ---------------------------------------------------------------------------

/** A single SHAP-derived feature contribution, normalised 0-100. */
export interface TopReason {
  feature: string;
  /** Relative share of total SHAP magnitude [0, 100]. */
  impact:  number;
}

/** Full SHAP explanation envelope embedded in churn DomainPrediction.details. */
export interface ChurnExplanation {
  method:      "shap" | "fallback" | "unavailable";
  /** Fraction of total SHAP magnitude explained by top_n drivers [0-1]. */
  confidence:  number;
  top_reasons: TopReason[];
}

// ---------------------------------------------------------------------------
// Core prediction envelope
// ---------------------------------------------------------------------------

export interface DomainPrediction {
  /** Probability that the risk event occurs [0.0, 1.0]. */
  probability:   number;
  /** Categorical risk level derived from probability. */
  risk_level:    RiskLevel;
  /** Which prediction engine produced this result. */
  source:        PredictionSource;
  /** Model confidence [0, 100]. */
  confidence:    number;
  /** ISO-8601 UTC timestamp when the prediction was generated. */
  timestamp:     string;
  /** Registry version string, e.g. "xgboost_v25" or "rule_engine_v1". */
  model_version: string;
  /** Prediction domain. */
  domain:        PredictionDomain | string;
  /** Pipeline status. */
  status:        PredictionStatus;
  /** Domain-specific additional context. */
  details?:      Record<string, unknown>;
  /** Human-readable feature drivers (SHAP / rule findings). */
  drivers?:      string[];
  /** Error message when status === "error". */
  error?:        string | null;
  /** The entity this prediction was run against. */
  entity?:       Record<string, string> | null;
  /** Embedded validation result. */
  validation?:   PredictionValidation;
}

// ---------------------------------------------------------------------------
// Operational metrics (real-time measurements, no ML)
// ---------------------------------------------------------------------------

export interface OperationalMetrics {
  /** Towers with a NetworkMetric event in the last 24 h. */
  active_towers:    number;
  /** Total CDR records in the database. */
  processed_cdrs:   number;
  /** Total alerts ever generated. */
  alerts_generated: number;
  /** Total tickets ever created. */
  tickets_created:  number;
  /** Average agent pipeline execution time in milliseconds. */
  avg_execution_ms: number;
}

// ---------------------------------------------------------------------------
// Summary response
// ---------------------------------------------------------------------------

export interface PredictionsSummaryResponse {
  status:       string;
  generated_at: string;
  operator_id:  string;
  predictions: {
    churn:           DomainPrediction;
    fraud:           DomainPrediction;
    congestion:      DomainPrediction;
    revenue_leakage: DomainPrediction;
    tower_failure:   DomainPrediction;
  };
  operational: OperationalMetrics;
}

// ---------------------------------------------------------------------------
// UI helpers
// ---------------------------------------------------------------------------

export const RISK_COLOR: Record<RiskLevel, string> = {
  CRITICAL: "text-red-400",
  HIGH:     "text-orange-400",
  MEDIUM:   "text-yellow-400",
  LOW:      "text-emerald-400",
};

export const RISK_BG: Record<RiskLevel, string> = {
  CRITICAL: "bg-red-500/15 text-red-400 border-red-500/30",
  HIGH:     "bg-orange-500/15 text-orange-400 border-orange-500/30",
  MEDIUM:   "bg-yellow-500/15 text-yellow-400 border-yellow-500/30",
  LOW:      "bg-emerald-500/15 text-emerald-400 border-emerald-500/30",
};

export const RISK_GRADIENT: Record<RiskLevel, string> = {
  CRITICAL: "from-red-500/20 to-red-500/5",
  HIGH:     "from-orange-500/20 to-orange-500/5",
  MEDIUM:   "from-yellow-500/20 to-yellow-500/5",
  LOW:      "from-emerald-500/20 to-emerald-500/5",
};

export const RISK_BAR: Record<RiskLevel, string> = {
  CRITICAL: "bg-red-400",
  HIGH:     "bg-orange-400",
  MEDIUM:   "bg-yellow-400",
  LOW:      "bg-emerald-400",
};

export const SOURCE_BADGE: Record<PredictionSource, string> = {
  "XGBoost":                        "bg-blue-500/15 text-blue-300 border-blue-500/30",
  "Prophet":                        "bg-violet-500/15 text-violet-300 border-violet-500/30",
  "Ensemble (XGBoost + Prophet)":   "bg-teal-500/15 text-teal-300 border-teal-500/30",
  "Rule Engine":                    "bg-amber-500/15 text-amber-300 border-amber-500/30",
  "Unavailable":                    "bg-zinc-500/15 text-zinc-400 border-zinc-500/30",
};

/** Returns "Xm ago", "Xs ago", or "just now". */
export function relativeTime(isoStr: string): string {
  if (!isoStr) return "unknown";
  const diff = (Date.now() - new Date(isoStr).getTime()) / 1000;
  if (diff < 5)    return "just now";
  if (diff < 60)   return `${Math.floor(diff)}s ago`;
  if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
  return `${Math.floor(diff / 3600)}h ago`;
}
