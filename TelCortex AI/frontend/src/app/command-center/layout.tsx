import type { Metadata } from "next";
import CommandCenterProviders from "@/components/command-center/CommandCenterProviders";

export const metadata: Metadata = {
  title: "AI Command Center — TelCortex AI",
  description: "Autonomous AI-driven telecom operations intelligence for executive and NOC teams.",
};

export default function CommandCenterLayout({ children }: { children: React.ReactNode }) {
  return <CommandCenterProviders>{children}</CommandCenterProviders>;
}
