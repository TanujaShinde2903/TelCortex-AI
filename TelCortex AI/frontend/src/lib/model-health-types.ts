/**
 * model-health-types
 * ==================
 * TypeScript contracts for the /api/model-health/* endpoints.
 *
 * Maps onto the ModelHealth SQLAlchemy model and the
 * ModelHealthService response envelope.
 */

// ---------------------------------------------------------------------------
// Primitives
// ---------------------------------------------------------------------------

export type HealthDomain =
  | "churn"
  | "fraud"
  | "congestion"
  | "revenue_leakage"
  | "tower_failure";

export type HealthGrade = "good" | "fair" | "poor" | "no_ml";

export type ModelAlgorithm =
  | "xgboost"
  | "lightgbm"
  | "random_forest"
  | "prophet"
  | "ensemble"
  | "rule_engine";

// ---------------------------------------------------------------------------
// Core health record
// ---------------------------------------------------------------------------

export interface ModelHealthRecord {
  id:               number | null;
  domain:           HealthDomain | string;
  model_version:    string;
  algorithm:        ModelAlgorithm | string;

  /** Standard classification metrics [0.0, 1.0] — null for rule engines */
  accuracy:  number | null;
  precision: number | null;
  recall:    number | null;
  f1:        number | null;
  roc_auc:   number | null;

  training_samples: number | null;
  feature_count:    number | null;

  is_active:    boolean;
  health_grade: HealthGrade;
  notes:        string | null;

  /** ISO-8601 — when this model version was trained */
  last_trained_at: string | null;
  /** ISO-8601 — when this record was written to the DB */
  recorded_at:     string | null;

  /** Domain-specific extended metrics (e.g. cv_roc_auc_mean, rmse) */
  extra: Record<string, number | string | null>;
}

// ---------------------------------------------------------------------------
// API response shapes
// ---------------------------------------------------------------------------

export interface ModelHealthSummary {
  total_domains:    number;
  ml_models_active: number;
  rule_engines:     number;
  healthy:          number;   // grade === "good"
  degraded:         number;   // grade === "fair"
  at_risk:          number;   // grade === "poor"
  no_ml:            number;   // grade === "no_ml" (rule engine only)
}

export interface AllHealthResponse {
  status:       string;
  generated_at: string;
  summary:      ModelHealthSummary;
  data: {
    churn:           ModelHealthRecord;
    fraud:           ModelHealthRecord;
    congestion:      ModelHealthRecord;
    revenue_leakage: ModelHealthRecord;
    tower_failure:   ModelHealthRecord;
  };
}

export interface DomainHealthResponse {
  status:       string;
  generated_at: string;
  data: {
    active:   ModelHealthRecord;
    history?: ModelHealthRecord[];
  };
}

// ---------------------------------------------------------------------------
// UI helpers
// ---------------------------------------------------------------------------

export const GRADE_COLOR: Record<HealthGrade, string> = {
  good:  "text-emerald-400",
  fair:  "text-yellow-400",
  poor:  "text-red-400",
  no_ml: "text-zinc-400",
};

export const GRADE_BG: Record<HealthGrade, string> = {
  good:  "bg-emerald-500/15 text-emerald-400 border-emerald-500/30",
  fair:  "bg-yellow-500/15  text-yellow-400  border-yellow-500/30",
  poor:  "bg-red-500/15     text-red-400     border-red-500/30",
  no_ml: "bg-zinc-500/15   text-zinc-400    border-zinc-500/30",
};

export const GRADE_DOT: Record<HealthGrade, string> = {
  good:  "bg-emerald-400",
  fair:  "bg-yellow-400",
  poor:  "bg-red-400",
  no_ml: "bg-zinc-500",
};

export const GRADE_LABEL: Record<HealthGrade, string> = {
  good:  "Healthy",
  fair:  "Degraded",
  poor:  "At Risk",
  no_ml: "Rule Engine",
};

export const ALGO_BADGE: Partial<Record<ModelAlgorithm | string, string>> = {
  xgboost:       "bg-blue-500/15 text-blue-300 border-blue-500/30",
  lightgbm:      "bg-teal-500/15 text-teal-300 border-teal-500/30",
  random_forest: "bg-green-500/15 text-green-300 border-green-500/30",
  prophet:       "bg-violet-500/15 text-violet-300 border-violet-500/30",
  ensemble:      "bg-sky-500/15 text-sky-300 border-sky-500/30",
  rule_engine:   "bg-amber-500/15 text-amber-300 border-amber-500/30",
};

export const DOMAIN_LABEL: Record<HealthDomain | string, string> = {
  churn:           "Churn",
  fraud:           "Fraud",
  congestion:      "Congestion",
  revenue_leakage: "Revenue Leakage",
  tower_failure:   "Tower Failure",
};

/** Metric percentage bar colour — AUC-based */
export function metricBarColor(value: number | null): string {
  if (value === null) return "bg-zinc-600";
  if (value >= 0.80) return "bg-emerald-400";
  if (value >= 0.65) return "bg-yellow-400";
  return "bg-red-400";
}

/** Format a fractional metric (0-1) as "84.3%" or "—" */
export function fmtMetric(v: number | null): string {
  if (v === null) return "—";
  return `${(v * 100).toFixed(1)}%`;
}

/** Format ISO timestamp as relative e.g. "3d ago" */
export function relativeTrainedAt(iso: string | null): string {
  if (!iso) return "never";
  const diffMs = Date.now() - new Date(iso).getTime();
  const diffSec = diffMs / 1000;
  if (diffSec < 60)       return "just now";
  if (diffSec < 3600)     return `${Math.floor(diffSec / 60)}m ago`;
  if (diffSec < 86400)    return `${Math.floor(diffSec / 3600)}h ago`;
  if (diffSec < 86400 * 7) return `${Math.floor(diffSec / 86400)}d ago`;
  return new Date(iso).toLocaleDateString();
}
