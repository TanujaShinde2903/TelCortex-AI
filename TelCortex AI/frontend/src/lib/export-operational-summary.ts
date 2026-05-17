import type { CommandCenterSnapshot } from "@/lib/command-center-types";
import type { ExecutiveCopilotResponse } from "@/lib/copilot-types";

export function downloadTextFile(filename: string, content: string) {
  const blob = new Blob([content], { type: "text/plain;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.rel = "noopener";
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export function buildOperationalSummaryExport(data: CommandCenterSnapshot, generatedLabel: string): string {
  const ex = data.executive_risk;
  const orch = data.multi_agent_orchestration;
  const lines: string[] = [
    "TELCORTEX AI — OPERATIONAL SUMMARY",
    `Generated: ${generatedLabel}`,
    "",
    "--- EXECUTIVE POSTURE ---",
    `Operational risk score: ${ex.operational_risk_score}`,
    `Business impact severity: ${ex.business_impact_severity}`,
    `Trend: ${ex.trend}`,
    `Churn exposure (model): ${ex.estimated_churn_exposure_pct}%`,
    `Impacted subscribers (24h): ${ex.impacted_subscribers}`,
    `Open incident tickets: ${ex.open_incident_tickets}`,
    "",
    "--- UNIFIED DECISION ---",
    orch?.unified_decision?.statement ?? "—",
    "",
    "--- TOP INCIDENTS ---",
  ];
  for (const it of (data.incident_intelligence || []).slice(0, 8)) {
    lines.push(`[${it.ai_priority_level || "?"}] ${it.message}`);
  }
  lines.push("", "--- PREDICTIVE (TOP) ---");
  for (const p of (data.predictive_insights || []).slice(0, 4)) {
    lines.push(`• ${p.message}`);
  }
  lines.push("", "--- BUSINESS IMPACT (MODELED) ---", data.business_impact_simulation?.narrative || "—");
  lines.push("", "--- RECOMMENDED ACTIONS ---");
  for (const a of (data.recommended_actions || []).slice(0, 8)) {
    lines.push(`• ${a.title} (${a.priority})`);
  }
  if (orch?.executive_ai_summary?.headline) {
    lines.push("", "--- EXECUTIVE AI NARRATIVE ---", orch.executive_ai_summary.headline);
  }
  return lines.join("\n");
}

export function buildCopilotBriefingExport(payload: ExecutiveCopilotResponse): string {
  const lines = [
    "TELCORTEX AI — EXECUTIVE COPILOT BRIEFING",
    "",
    "EXECUTIVE SUMMARY",
    payload.executive_summary,
    "",
    "ROOT CAUSE ANALYSIS",
    payload.root_cause_analysis,
    "",
    "BUSINESS IMPACT",
    payload.business_impact,
    "",
    `AI CONFIDENCE: ${(payload.ai_confidence_level * 100).toFixed(0)}%`,
    "",
    "RECOMMENDED EXECUTIVE ACTIONS",
    ...payload.recommended_executive_actions.map((a) => `• ${a}`),
    "",
    "STABILIZATION OUTLOOK",
    payload.stabilization_outlook,
  ];
  if (payload.briefing_document) {
    lines.push("", "FULL BRIEFING DOCUMENT", payload.briefing_document);
  }
  return lines.join("\n");
}

function escapeHtml(s: string) {
  return s
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

/** Opens print dialog — user can Save as PDF (enterprise workflow).
 *  Uses a Blob URL so the browser does not treat it as a blocked blank popup.
 *  Falls back to a plain-text download if the popup is still blocked.
 */
export function openPrintableBriefing(title: string, plainBody: string) {
  const safeTitle = escapeHtml(title);
  const safeBody = escapeHtml(plainBody);
  const html = `<!DOCTYPE html><html><head><meta charset="utf-8"/><title>${safeTitle}</title>
  <style>
    body { font-family: ui-sans-serif, system-ui, sans-serif; padding: 32px; max-width: 720px; margin: 0 auto; color: #111; line-height: 1.5; }
    h1 { font-size: 18px; border-bottom: 1px solid #ddd; padding-bottom: 8px; }
    pre { white-space: pre-wrap; font-size: 12px; font-family: ui-monospace, monospace; }
    @media print { body { padding: 16px; } }
  </style></head><body><h1>${safeTitle}</h1><pre>${safeBody}</pre></body></html>`;

  const blob = new Blob([html], { type: "text/html;charset=utf-8" });
  const url = URL.createObjectURL(blob);

  const w = window.open(url, "_blank");
  if (!w) {
    // Popup still blocked — fall back to downloading the text file
    URL.revokeObjectURL(url);
    downloadTextFile(`${title.replace(/[^a-zA-Z0-9_-]/g, "_")}.txt`, plainBody);
    return;
  }

  // Give the page a moment to render before triggering the print dialog
  setTimeout(() => {
    w.print();
    // Revoke after a delay to allow the browser to load the blob
    setTimeout(() => URL.revokeObjectURL(url), 60_000);
  }, 400);
}
