"use client";

import type { ReactNode } from "react";
import { ThemeProvider } from "@/contexts/ThemeContext";
import { SocketProvider } from "@/contexts/SocketContext";
import { DashboardProvider } from "@/contexts/DashboardContext";
import { OperatorProvider } from "@/contexts/OperatorContext";
import Sidebar from "@/components/layout/Sidebar";
import ConnectionBanner from "@/components/ui/connection-banner";
import { ErrorBoundary } from "@/components/ui/error-boundary";
import AlertSoundHandler from "@/components/ui/alert-sound-handler";

export function Providers({ children }: { children: ReactNode }) {
  return (
    <OperatorProvider>
      <ThemeProvider>
        <SocketProvider>
          <DashboardProvider>
            <AlertSoundHandler />
            <Sidebar>
              <ConnectionBanner />
              <ErrorBoundary>{children}</ErrorBoundary>
            </Sidebar>
          </DashboardProvider>
        </SocketProvider>
      </ThemeProvider>
    </OperatorProvider>
  );
}
