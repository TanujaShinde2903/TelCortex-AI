import RetentionCampaignDashboard from "@/components/dashboard/RetentionCampaignDashboard";

export default function RetentionPage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-lg font-bold text-foreground">Retention Campaigns</h1>
        <p className="text-xs text-muted-foreground mt-0.5">
          AI-generated personalised emails | Human approval before sending | Feedback loop
        </p>
      </div>
      <RetentionCampaignDashboard />
    </div>
  );
}
