"use client";

import React, {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useState,
} from "react";
import type { CommandCenterSnapshot } from "@/lib/command-center-types";
import {
  buildProvenanceRegistry,
  type MetricProvenance,
} from "@/lib/command-center-provenance";
import ProvenanceDrawer from "@/components/command-center/ProvenanceDrawer";

interface ProvenanceContextValue {
  openProvenance: (id: string) => void;
  hasProvenance: (id: string) => boolean;
}

const ProvenanceContext = createContext<ProvenanceContextValue | null>(null);

export function ProvenanceProvider({
  snapshot,
  children,
}: {
  snapshot: CommandCenterSnapshot;
  children: React.ReactNode;
}) {
  const registry = useMemo(
    () => buildProvenanceRegistry(snapshot),
    [snapshot],
  );
  const [active, setActive] = useState<MetricProvenance | null>(null);

  const openProvenance = useCallback(
    (id: string) => {
      const metric = registry.get(id);
      if (metric) setActive(metric);
    },
    [registry],
  );

  const hasProvenance = useCallback(
    (id: string) => registry.has(id),
    [registry],
  );

  const value = useMemo(
    () => ({ openProvenance, hasProvenance }),
    [openProvenance, hasProvenance],
  );

  return (
    <ProvenanceContext.Provider value={value}>
      {children}
      <ProvenanceDrawer metric={active} onClose={() => setActive(null)} />
    </ProvenanceContext.Provider>
  );
}

export function useProvenance(): ProvenanceContextValue {
  const ctx = useContext(ProvenanceContext);
  if (!ctx) {
    throw new Error("useProvenance must be used within ProvenanceProvider");
  }
  return ctx;
}
