// ?? Findings Aggregator types ?????????????????????????????????????????????

export interface AgentSummary {
  total: number;
  high_risk: number;
  critical: number;
  avg_risk: number;
  top_findings: string[];
}

export interface SeverityBreakdown {
  critical: number;
  high: number;
  medium: number;
  low: number;
}

export interface CriticalFinding {
  risk_score: number;
  agent: string;
  finding: string;
}

export interface AnalyticsSummary {
  batch_id: string;
  total_cdrs_processed: number;
  high_risk_subscribers: number;
  revenue_leakage_events: number;
  network_incidents: number;
  qos_violations: number;
  fraud_cases: number;
  cx_incidents: number;
  churn_risk_high_count: number;
  affected_customers: number;
  estimated_revenue_at_risk: number;
  severity_breakdown: SeverityBreakdown;
  agent_summaries: Record<string, AgentSummary>;
  critical_findings: CriticalFinding[];
  top_recommended_actions: string[];
}

// ?? AI Decision Engine types ??????????????????????????????????????????????

export interface RevenueRisk {
  fraud_exposure_inr: number;
  leakage_exposure_inr: number;
  churn_arpu_at_risk_inr: number;
  sla_penalty_risk_inr: number;
  total_at_risk_inr: number;
}

export interface CustomerImpact {
  affected_subscribers: number;
  high_value_at_risk: number;
  churn_risk_high: number;
  cx_score_avg: number;
}

export interface RecommendedAction {
  priority: number;
  action: string;
  owner: string;
  timeline: string;
}

export interface PriorityMatrix {
  critical: string[];
  high: string[];
  medium: string[];
  low: string[];
}

export interface ExecutiveDecision {
  executive_summary: string;
  root_causes: string[];
  business_impact: string;
  revenue_risk: RevenueRisk;
  customer_impact: CustomerImpact;
  recommended_actions: RecommendedAction[];
  priority_matrix: PriorityMatrix;
  executive_actions: string[];
  ai_confidence_score: number;
  analysis_engine: string;
  priority: "critical" | "high" | "medium" | "low";
  batch_id?: string;
  total_cdrs_analyzed?: number;
  error?: string;
}

// ?? Business Outcomes ?????????????????????????????????????????????????????

export interface BusinessOutcomes {
  tickets_created: number;
  actions_triggered: number;
  revenue_protected: number;
}

// ?? Unified Response ??????????????????????????????????????????????????????

export interface UnifiedAnalysisResponse {
  analytics_summary: AnalyticsSummary;
  executive_decision: ExecutiveDecision;
  business_outcomes: BusinessOutcomes;
}

// ?? API wrapper type ??????????????????????????????????????????????????????

export interface UnifiedAnalysisApiResponse {
  /** "ok" on success, "error" on failure -- matches TelCortex api_response() format */
  status: string;
  data: UnifiedAnalysisResponse;
  message: string;
}
