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
}

export interface CopilotChatTurn {
  id: string;
  role: "user" | "assistant";
  userText?: string;
  payload?: ExecutiveCopilotResponse;
}
