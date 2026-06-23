export interface ForecastFeature {
  name: string;
  value?: string | number | boolean | null;
  importance?: number | string | null;
  direction?: string;
  type?: string;
}

export interface ForecastValidationStatus {
  validated: boolean | null;
  confidence: number | null;
  validated_at: string | null;
  checks_passed: number;
  checks_failed: number;
  warnings: string[];
  errors: string[];
  status: "passed" | "failed" | "not_applicable" | string;
}

export interface ForecastAuditRecord {
  forecast_id: string;
  generated_at: string;
  source_model: string;
  model_version: string;
  prediction_source: string;
  features_used: ForecastFeature[];
  confidence: number;
  validation_status: ForecastValidationStatus;
  probability_pct?: number;
  prediction_type?: string;
  domain?: string;
  forecast_origin?: string;
  is_ml?: boolean;
  horizon_minutes?: number;
  severity?: string;
  message?: string;
  drivers?: string[];
  entity?: {
    tower_id?: string | null;
    subscriber_id?: string | null;
  };
}

export interface ForecastAuditListResponse {
  generated_at: string;
  count: number;
  forecasts: ForecastAuditRecord[];
}
