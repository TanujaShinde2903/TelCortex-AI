import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Executive AI Copilot — TelCortex AI",
  description:
    "Leadership-facing operational advisor: synthesizes incidents, predictions, orchestration, and business impact from live telecom intelligence.",
};

export default function ExecutiveCopilotLayout({ children }: { children: React.ReactNode }) {
  return children;
}
