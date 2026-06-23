// TypeScript types for the Churn Intelligence API (/api/churn/*)

/** Structured SHAP reason returned by prediction_service.predict_churn() */
export interface TopReason {
  feature: string;
  impact:  number;   // 0-100, normalised share of total SHAP magnitude
}

/** Full SHAP explanation envelope embedded in predict_churn() details */
export interface ChurnExplanation {
  method:      "shap" | "fallback" | "unavailable";
  confidence:  number;    // 0-1: fraction of total SHAP covered by top_n
  top_reasons: TopReason[];
}

export interface ShapDriver {
  feature: string;
  value: number;
  shap_impact: number;
  direction: "increases_churn" | "decreases_churn";
}

export interface SubscriberChurnScore {
  id: number;
  subscriber_id: string;
  operator_id: string;
  churn_probability: number;        // 0.0 â€“ 1.0
  risk_tier: "critical" | "high" | "medium" | "low";
  retention_action: string | null;
  shap_top_drivers: ShapDriver[];
  model_version: string | null;
  scored_at: string | null;          // ISO-8601
}

export interface SubscriberChurnDetail extends SubscriberChurnScore {
  feature_snapshot: Record<string, number>;
  full_shap_drivers: ShapDriver[];
}

export interface ChurnSubscribersResponse {
  total: number;
  page: number;
  per_page: number;
  pages: number;
  threshold: number;
  items: SubscriberChurnScore[];
}

export interface ChurnExplainResponse {
  status: string;
  data: SubscriberChurnDetail;
}

export interface ModelMetrics {
  id: number;
  model_version: string;
  algorithm: string;
  accuracy: number | null;
  precision: number | null;
  recall: number | null;
  f1: number | null;
  roc_auc: number | null;
  training_samples: number | null;
  feature_count: number | null;
  notes: string | null;
  trained_at: string | null;             // ISO-8601
  // Cross-validation scores
  cv_roc_auc_mean: number | null;
  cv_roc_auc_std: number | null;
  cv_f1_mean: number | null;
  cv_f1_std: number | null;
  // Threshold + detailed reports
  optimal_threshold: number | null;
  feature_importances: Record<string, number> | null;
  confusion_matrix: number[][] | null;   // [[TN,FP],[FN,TP]]
  classification_report: Record<string, Record<string, number>> | null;
}

export interface ChurnHealth {
  model_loaded: boolean;
  version: string | null;
  accuracy: number | null;
  roc_auc: number | null;
  optimal_threshold: number | null;
  training_date: string | null;
  total_scored_subscribers: number;
  available_versions: string[];
  total_versions: number;
}

export interface ModelMetricsResponse {
  status: string;
  data: ModelMetrics;
}

/** Colour mapping helpers for risk tiers */
export const RISK_TIER_COLOURS: Record<string, string> = {
  critical: "text-red-400",
  high: "text-orange-400",
  medium: "text-yellow-400",
  low: "text-emerald-400",
};

export const RISK_TIER_BG: Record<string, string> = {
  critical: "bg-red-500/15 text-red-400 border-red-500/30",
  high: "bg-orange-500/15 text-orange-400 border-orange-500/30",
  medium: "bg-yellow-500/15 text-yellow-400 border-yellow-500/30",
  low: "bg-emerald-500/15 text-emerald-400 border-emerald-500/30",
};

export const METRIC_GRADE = (value: number | null): string => {
  if (value === null) return "text-muted-foreground";
  if (value >= 0.8) return "text-emerald-400";
  if (value >= 0.65) return "text-yellow-400";
  return "text-red-400";
};

// â”€â”€ Churn Outlook types (/api/churn/outlook) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€ //

export interface ChurnOutlookDriver {
  feature: string;
  impact_pct: number;
}

export interface ChurnOutlookResponse {
  total_subscribers: number;
  high_risk_subscribers: number;
  expected_churners_30d: number;
  revenue_at_risk: number;
  top_churn_drivers: ChurnOutlookDriver[];
  recommended_focus: string;
}

export interface ChurnOutlookCustomer {
  subscriber_id: string;
  churn_probability: number;
  risk_tier: "critical" | "high";
  retention_action: string | null;
  top_shap_driver: {
    feature: string;
    shap_impact: number;
    direction: "increases_churn" | "decreases_churn";
  } | null;
}

// â”€â”€ AI Churn Intelligence types (/api/churn/intelligence) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€ //

export interface ChurnIntelDriver {
  feature: string;
  label: string;
  impact_pct: number;
}

export interface ChurnIntelCustomer {
  customer_id: string;
  risk_score: number;            // 0â€“100
  churn_probability: number;     // 0.0â€“1.0
  risk_tier: string;
  primary_reason: string;
  recommended_action: string;
}

export interface ChurnIntelNarrative {
  executive_summary: string;
  customers_at_risk: number;
  top_churn_reasons: string[];
  revenue_at_risk: string;
  recommended_actions: string[];
  retention_strategy: string;
  engine: string;
  status?: "generating" | "ready";
  model?: string;
  latency_ms?: number;
  fallback_reason?: string;
}

export interface ChurnIntelligenceResponse {
  operator_id: string;
  total_customers: number;
  predicted_churners: number;
  expected_churners_30d: number;
  revenue_at_risk: number;
  revenue_at_risk_formatted: string;
  estimated_revenue_saved: number;
  estimated_revenue_saved_formatted: string;
  churn_distribution: { low: number; medium: number; high: number; critical: number };
  top_churn_drivers: ChurnIntelDriver[];
  recommended_focus: string;
  high_risk_customers: ChurnIntelCustomer[];
  ai: ChurnIntelNarrative;
}
