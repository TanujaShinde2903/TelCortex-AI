"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

const STORAGE_EXEC = "TelCortex_executive_mode";
const STORAGE_DEMO = "TelCortex_demo_mode";
const STORAGE_SCENARIO = "TelCortex_demo_scenario";

export const DEMO_SCENARIOS = [
  { id: "default", label: "Balanced load", description: "Standard demo mix" },
  { id: "congestion", label: "Critical congestion", description: "RAN stress & anomaly weighting" },
  { id: "sla_breach", label: "SLA breach risk", description: "Latency / drop trajectory emphasis" },
  { id: "churn_amplification", label: "Churn amplification", description: "QoS + leakage coupling" },
  { id: "fraud_escalation", label: "Fraud escalation", description: "Fraud & assurance signals" },
  { id: "multi_agent", label: "Multi-agent coordination", description: "Full-stack orchestration stress" },
] as const;

export type DemoScenarioId = (typeof DEMO_SCENARIOS)[number]["id"];

type Ctx = {
  executiveMode: boolean;
  demoMode: boolean;
  scenario: DemoScenarioId;
  setExecutiveMode: (v: boolean) => void;
  setDemoMode: (v: boolean) => void;
  setScenario: (v: DemoScenarioId) => void;
};

const DemoExecutiveContext = createContext<Ctx | null>(null);

export function DemoExecutiveProvider({ children }: { children: ReactNode }) {
  const [executiveMode, setExecutiveModeState] = useState(false);
  const [demoMode, setDemoModeState] = useState(false);
  const [scenario, setScenarioState] = useState<DemoScenarioId>("default");

  useEffect(() => {
    try {
      setExecutiveModeState(localStorage.getItem(STORAGE_EXEC) === "1");
      setDemoModeState(localStorage.getItem(STORAGE_DEMO) === "1");
      const s = localStorage.getItem(STORAGE_SCENARIO) as DemoScenarioId | null;
      if (s && DEMO_SCENARIOS.some((x) => x.id === s)) setScenarioState(s);
    } catch {
      /* ignore */
    }
  }, []);

  const setExecutiveMode = useCallback((v: boolean) => {
    setExecutiveModeState(v);
    try {
      localStorage.setItem(STORAGE_EXEC, v ? "1" : "0");
    } catch {
      /* ignore */
    }
  }, []);

  const setDemoMode = useCallback((v: boolean) => {
    setDemoModeState(v);
    try {
      localStorage.setItem(STORAGE_DEMO, v ? "1" : "0");
    } catch {
      /* ignore */
    }
  }, []);

  const setScenario = useCallback((v: DemoScenarioId) => {
    setScenarioState(v);
    try {
      localStorage.setItem(STORAGE_SCENARIO, v);
    } catch {
      /* ignore */
    }
  }, []);

  const value = useMemo(
    () => ({ executiveMode, demoMode, scenario, setExecutiveMode, setDemoMode, setScenario }),
    [executiveMode, demoMode, scenario, setExecutiveMode, setDemoMode, setScenario]
  );

  return <DemoExecutiveContext.Provider value={value}>{children}</DemoExecutiveContext.Provider>;
}

export function useDemoExecutive() {
  const ctx = useContext(DemoExecutiveContext);
  if (!ctx) {
    throw new Error("useDemoExecutive must be used within DemoExecutiveProvider");
  }
  return ctx;
}
