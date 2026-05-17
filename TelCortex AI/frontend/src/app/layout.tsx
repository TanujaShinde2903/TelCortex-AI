import type { Metadata } from "next";
import "./globals.css";
import { Providers } from "./providers";
import { ThemedToaster } from "@/components/ui/themed-toaster";
import ChatWidget from "@/components/chatbot/ChatWidget";

export const metadata: Metadata = {
  title: "TelCortex AI — Telecom Intelligence Platform",
  description: "Multi-agent AI platform for telecom CDR analysis",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" className="dark" suppressHydrationWarning>
      <body style={{ fontFamily: "Inter, system-ui, -apple-system, sans-serif" }}>
        <Providers>
          {children}
          <ThemedToaster />
          <ChatWidget />
        </Providers>
      </body>
    </html>
  );
}
