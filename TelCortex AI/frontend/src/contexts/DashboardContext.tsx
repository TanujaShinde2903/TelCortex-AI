"use client";

import { createContext, useContext, useState, useCallback, useEffect, type ReactNode } from "react";
import { useSocketContext } from "./SocketContext";
import { apiFetch } from "@/lib/utils";

export interface DashboardStats {
  total_records: number;
  total_analyses: number;
  active_alerts: number;
  critical_alerts: number;
  avg_risk_score: number;
  avg_quality_score: number;
  drop_rate: number;
  risk_by_agent: Record<string, number>;
}

interface DashboardContextValue {
  stats: DashboardStats | null;
  loading: boolean;
  refreshKey: number;
  triggerRefresh: () => void;
}

const DashboardContext = createContext<DashboardContextValue | null>(null);

export function DashboardProvider({ children }: { children: ReactNode }) {
  const { batchProgress, streamState } = useSocketContext();
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [loading, setLoading] = useState(false);
  const [refreshKey, setRefreshKey] = useState(0);

  const triggerRefresh = useCallback(() => {
    setRefreshKey((k) => k + 1);
  }, []);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    apiFetch<DashboardStats>("/api/metrics/dashboard")
      .then((res) => {
        if (!cancelled) setStats(res.data);
      })
      .catch(() => {})
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => { cancelled = true; };
  }, [refreshKey]);

  useEffect(() => {
    if (batchProgress?.type === "batch_completed") {
      setTimeout(triggerRefresh, 1000);
    }
  }, [batchProgress, triggerRefresh]);

  useEffect(() => {
    if (!streamState.running) return;
    const interval = setInterval(triggerRefresh, 5000);
    return () => clearInterval(interval);
  }, [streamState.running, triggerRefresh]);

  return (
    <DashboardContext.Provider value={{ stats, loading, refreshKey, triggerRefresh }}>
      {children}
    </DashboardContext.Provider>
  );
}

export function useDashboardContext() {
  const ctx = useContext(DashboardContext);
  if (!ctx) throw new Error("useDashboardContext must be used within DashboardProvider");
  return ctx;
}
