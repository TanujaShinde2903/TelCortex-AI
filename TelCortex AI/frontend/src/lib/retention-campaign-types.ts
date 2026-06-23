// TypeScript types for the Retention Campaign pipeline

export type CampaignStatus = "pending" | "approved" | "rejected" | "sent";
export type CampaignFeedback = "offer_accepted" | "retained" | "churned" | "no_response";

export interface OfferDetails {
  type: string;
  icon: string;
  headline: string;
  benefits: string[];
  discount_pct?: number;
  duration_months?: number;
  credit_inr?: number;
}

export interface RetentionCampaign {
  id: number;
  subscriber_id: string;
  operator_id: string;
  subscriber_email: string | null;
  churn_probability: number;
  risk_tier: string;
  retention_action: string;
  primary_reason: string;
  strategy_title: string;
  strategy_detail: string;
  offer_details: OfferDetails;
  email_subject: string;
  email_body: string;
  status: CampaignStatus;
  manager_notes: string | null;
  created_at: string;
  reviewed_at: string | null;
  sent_at: string | null;
  feedback: CampaignFeedback | null;
  feedback_at: string | null;
  feedback_notes: string | null;
}

export interface CampaignListResponse {
  total: number;
  page: number;
  per_page: number;
  pages: number;
  items: RetentionCampaign[];
}

export interface CampaignStats {
  pending: number;
  approved: number;
  rejected: number;
  sent: number;
  total: number;
  feedback: Partial<Record<CampaignFeedback, number>>;
}

export const STATUS_STYLES: Record<CampaignStatus, string> = {
  pending:  "bg-amber-500/15 text-amber-400 border-amber-500/30",
  approved: "bg-emerald-500/15 text-emerald-400 border-emerald-500/30",
  rejected: "bg-red-500/15 text-red-400 border-red-500/30",
  sent:     "bg-blue-500/15 text-blue-400 border-blue-500/30",
};

export const STATUS_LABELS: Record<CampaignStatus, string> = {
  pending:  "Pending Review",
  approved: "Approved",
  rejected: "Rejected",
  sent:     "Sent",
};

export const FEEDBACK_STYLES: Record<CampaignFeedback, string> = {
  offer_accepted: "bg-emerald-500/15 text-emerald-400 border-emerald-500/30",
  retained:       "bg-teal-500/15 text-teal-400 border-teal-500/30",
  churned:        "bg-red-500/15 text-red-400 border-red-500/30",
  no_response:    "bg-white/10 text-muted-foreground border-white/15",
};

export const FEEDBACK_LABELS: Record<CampaignFeedback, string> = {
  offer_accepted: "Offer Accepted",
  retained:       "Customer Retained",
  churned:        "Churned",
  no_response:    "No Response",
};

export const RISK_TIER_STYLE: Record<string, string> = {
  critical: "bg-red-500/15 text-red-400 border-red-500/30",
  high:     "bg-orange-500/15 text-orange-400 border-orange-500/30",
  medium:   "bg-amber-500/15 text-amber-400 border-amber-500/30",
  low:      "bg-emerald-500/15 text-emerald-400 border-emerald-500/30",
};
