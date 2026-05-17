"use client";

import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { API_URL } from "@/lib/utils";

export interface OperatorInfo {
  id: string;
  name: string;
  country_code: string;
  currency: string;
  arpu_inr: number;
  fraud_threshold: number;
  churn_threshold: number;
  threshold_overrides: Record<string, Record<string, unknown>>;
}

interface OperatorContextValue {
  operatorId: string;
  setOperatorId: (id: string) => void;
  operators: OperatorInfo[];
  currentOperator: OperatorInfo | null;
}

const OperatorContext = createContext<OperatorContextValue>({
  operatorId: "default",
  setOperatorId: () => {},
  operators: [],
  currentOperator: null,
});

const STORAGE_KEY = "TelCortex_operator";

export function OperatorProvider({ children }: { children: ReactNode }) {
  const [operatorId, setOperatorIdState] = useState<string>(() => {
    if (typeof window !== "undefined") {
      return localStorage.getItem(STORAGE_KEY) ?? "default";
    }
    return "default";
  });
  const [operators, setOperators] = useState<OperatorInfo[]>([]);

  useEffect(() => {
    const fetchOperators = async () => {
      try {
        const res = await fetch(`${API_URL}/api/operators/`);
        const json = await res.json();
        if (json.data) setOperators(json.data);
      } catch {
        // Silently ignore — operators list is non-critical
      }
    };
    fetchOperators();
  }, []);

  const setOperatorId = (id: string) => {
    setOperatorIdState(id);
    if (typeof window !== "undefined") {
      localStorage.setItem(STORAGE_KEY, id);
    }
  };

  const currentOperator = operators.find((op) => op.id === operatorId) ?? null;

  return (
    <OperatorContext.Provider value={{ operatorId, setOperatorId, operators, currentOperator }}>
      {children}
    </OperatorContext.Provider>
  );
}

export function useOperatorContext() {
  return useContext(OperatorContext);
}
