"use client";

import { DemoExecutiveProvider } from "@/contexts/DemoExecutiveContext";
import type { ReactNode } from "react";

export default function CommandCenterProviders({ children }: { children: ReactNode }) {
  return <DemoExecutiveProvider>{children}</DemoExecutiveProvider>;
}
