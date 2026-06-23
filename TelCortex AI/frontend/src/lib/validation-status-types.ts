/** Validation dashboard — aggregated by ValidationService per Command Center section. */

export type ValidationSectionId = "detection" | "forecast" | "coordination" | "impact";

export interface SectionValidationStatus {
  section: ValidationSectionId;
  label: string;
  validated: boolean;
  confidence: number;
  warnings: string[];
  last_refresh: string;
  data_freshness_seconds: number;
  source: string;
  domains_checked?: string[];
}

export interface ValidationStatusDashboard {
  generated_at: string;
  source: string;
  sections: SectionValidationStatus[];
}
