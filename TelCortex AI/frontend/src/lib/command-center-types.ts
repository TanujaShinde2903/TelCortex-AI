import type { ValidationStatusDashboard } from "@/lib/validation-status-types";

export interface ImpactAxes {
  operational_impact: number;
  customer_impact: number;
  revenue_risk: number;
  churn_exposure: number;
  sla_risk: number;
  infrastructure_criticality: number;
}

export interface IncidentIntelItem {
  id: string;
  severity: string;
  agent_type: string;
  message: string;
  source_alert_id: number | null;
  priority_score: number;
  timestamp: string | null;
  ai_priority_level?: string;
  autonomous_priority_score?: number;
  priority_confidence?: number;
  impact_axes?: ImpactAxes;
  negotiation_adjustment?: number;
  negotiation_notes?: string[];
  recommended_action_type?: string;
}

export interface DegradationZone {
  tower_id: string;
  health: string;
  zone: string;
}

export interface DomainValidation {
  validated: boolean;
  confidence: number;
  validated_at?: string;
  warnings?: string[];
  errors?: string[];
}

export interface DomainPrediction {
  domain: string;
  probability: number;
  risk_level: string;
  source: string;
  confidence: number;
  timestamp: string;
  model_version: string;
  status?: string;
  validation?: DomainValidation;
  drivers?: string[];
  details?: Record<string, unknown>;
}

export type DomainPredictions = Record<string, DomainPrediction>;

export interface ContributingDomain {
  domain: string;
  probability: number;
  weight: number;
  contribution: number;
  risk_level: string;
  source: string;
  confidence: number;
  model_version: string;
  validated: boolean;
}

export interface MetricProvenancePayload {
  value: string;
  source: string;
  model_name: string;
  model_version: string;
  validated: boolean | null;
  confidence: number | null;
  generated_at: string | null;
}

export interface ExecutiveRisk {
  operational_risk_score: number;
  business_impact_severity: string;
  trend: string;
  estimated_churn_exposure_pct: number;
  impacted_subscribers: number;
  sla_penalty_exposure: number;
  open_incident_tickets: number;
  service_degradation_zones: DegradationZone[];
  source?: string;
  confidence?: number;
  timestamp?: string;
  contributing_domains?: ContributingDomain[];
  revenue_exposure_estimate?: RevenueExposureEstimate;
}

export interface RecommendedAction {
  id: string;
  title: string;
  rationale: string;
  priority: string;
  deploy_window: string;
  strategy_tier?: "immediate" | "preventive" | "long_term";
  confidence?: number;
  priority_tier?: string;
}

export interface ForecastMetadata {
  prediction_source: string;
  forecast_methodology: string;
  is_ml: boolean;
  confidence_pct: number;
  top_drivers: string[];
}

export interface PredictiveInsight {
  id: string;
  horizon_minutes: number;
  confidence: number;
  severity: string;
  message: string;
  prediction_type?: string;
  drivers?: string[];
  probability_pct?: number;
  forecast_origin?: "ml" | "heuristic";
  generated_at?: string;
  forecast_metadata?: ForecastMetadata;
  provenance?: MetricProvenancePayload;
}

export interface RevenueExposureEstimateInputs {
  affected_subscribers: number;
  arpu_inr_monthly_estimate: number;
  churn_exposure_pct: number;
  projection_window_hours: number;
  event_volume_multiplier: number;
  annualization_months: number;
}

export interface RevenueExposureEstimate {
  label: string;
  display_inr: string;
  raw_inr: number;
  is_estimate: boolean;
  disclaimer: string;
  inputs: RevenueExposureEstimateInputs;
  formula_short: string;
  formula_expression: string;
}

export interface BusinessImpactSimulation {
  horizon_hours: number;
  projected_subscribers_affected: number;
  churn_risk_delta_pct: number;
  sla_penalty_exposure_delta_pct: number;
  support_escalation_volume_delta_pct: number;
  operational_risk_amplification: number;
  narrative: string;
  model_confidence: number;
  provenance?: MetricProvenancePayload;
  revenue_exposure_estimate?: RevenueExposureEstimate;
}

export interface TimelineEvent {
  ts: string;
  phase: "detection" | "prediction" | "mitigation" | "recovery" | "stabilization" | string;
  label: string;
  detail: string;
  confidence: number;
}

export interface OrchestrationAgent {
  id: string;
  name: string;
  role: string;
  activity_score: number;
  confidence: number;
  contributing: boolean;
  escalation_active: boolean;
  domain_signal_summary: string;
}

export interface CollaborationEdge {
  source: string;
  target: string;
  relationship: string;
  collaboration_confidence: number;
  rationale: string;
}

export interface DivergentIntel {
  agents: string[];
  note: string;
  tension_score: number;
}

export interface AgentVote {
  agent_id: string;
  agent_name: string;
  vote: "Escalate" | "Monitor";
  escalation_active: boolean;
  confidence?: number;
  contributing?: boolean;
  activity_score?: number;
}

export interface ConsensusDetails {
  consensus_pct: number;
  unified_confidence_pct: number;
  agents_agreeing: number;
  agents_total: number;
  decision: string;
  agent_votes: AgentVote[];
  confidence_spread?: number;
  escalate_count?: number;
  monitor_count?: number;
}

export interface ConsensusPayload {
  per_agent_confidence: Record<string, number>;
  unified_decision_confidence: number;
  agreement_strength: number;
  confidence_spread: number;
  divergent_intelligence: DivergentIntel[];
}

export interface UnifiedDecision {
  statement: string;
  leading_agents: string[];
  synthesis_stage: string;
}

export interface ExecutiveAISummary {
  headline: string;
  operational_posture: string;
  business_risk_outlook: string;
  executive_attention_areas: string[];
  stabilization_outlook: string;
}

export interface OrchestrationMeta {
  active_agent_count: number;
  total_agents: number;
  pulse_agent_ids: string[];
  synthesis_stage: string;
  collaboration_pathways: number;
}

export interface MultiAgentOrchestration {
  agents: OrchestrationAgent[];
  collaboration_edges: CollaborationEdge[];
  consensus: ConsensusPayload;
  consensus_details?: ConsensusDetails;
  unified_decision: UnifiedDecision;
  executive_ai_summary: ExecutiveAISummary;
  orchestration_meta: OrchestrationMeta;
}

export interface CommandCenterSnapshot {
  generated_at: string;
  metrics_summary: Record<string, unknown>;
  domain_predictions?: Record<string, DomainPrediction>;
  validation_status?: ValidationStatusDashboard;
  incident_intelligence: IncidentIntelItem[];
  executive_risk: ExecutiveRisk;
  recommended_actions: RecommendedAction[];
  predictive_insights: PredictiveInsight[];
  business_impact_simulation: BusinessImpactSimulation;
  operations_timeline: TimelineEvent[];
  /** Present when API runs multi-agent orchestration layer */
  multi_agent_orchestration?: MultiAgentOrchestration;
  sla_headline: {
    overall_compliance?: number;
    non_compliant_towers?: number;
    estimated_penalty?: number;
    estimated_penalty_formatted?: string;
    enterprise_penalty_inr?: number;
    enterprise_towers_at_risk?: number;
    consumer_penalty_inr?: number;
    consumer_subscribers_affected?: number;
    top_offending_towers?: Array<{
      tower_id: string;
      cssr_pct: number;
      degradation_pct: number;
      penalty_inr: number;
    }>;
  };
}
