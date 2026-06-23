export interface CopilotEvidenceItem {
  metric: string;
  value: string;
  source: string;
  confidence: number | null;
  timestamp: string;
  validated?: boolean | null;
}

export interface CopilotProvenance {
  source: string;
  confidence: number;
  timestamp: string;
  services: string[];
  topic: string;
}

export interface ExecutiveCopilotResponse {
  executive_summary: string;
  root_cause_analysis: string;
  business_impact: string;
  ai_confidence_level: number;
  recommended_executive_actions: string[];
  stabilization_outlook: string;
  follow_up_suggestions: string[];
  query_intent: string;
  briefing_document: string | null;
  boardroom_header: string | null;
  llm_used?: boolean;
  evidence_sources?: Record<
    string,
    {
      source: string;
      model_version: string;
      confidence: number;
      validated: boolean;
      status: string;
    }
  >;
  grounded_evidence?: CopilotEvidenceItem[];
  provenance?: CopilotProvenance;
  grounding_policy?: string;
}

export interface CopilotChatTurn {
  id: string;
  role: "user" | "assistant";
  userText?: string;
  payload?: ExecutiveCopilotResponse;
}
