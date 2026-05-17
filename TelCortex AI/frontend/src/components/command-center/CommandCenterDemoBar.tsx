"use client";

import { useState } from "react";
import Link from "next/link";
import { API_URL } from "@/lib/utils";
import { DEMO_SCENARIOS, useDemoExecutive, type DemoScenarioId } from "@/contexts/DemoExecutiveContext";
import { Clapperboard, Loader2, Sparkles } from "lucide-react";

export default function CommandCenterDemoBar({ onAfterSimulate }: { onAfterSimulate: () => void }) {
  const { demoMode, scenario, setDemoMode, setScenario } = useDemoExecutive();
  const [running, setRunning] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);

  const runSimulation = async () => {
    setRunning(true);
    setMsg(null);
    try {
      const headers: Record<string, string> = { "Content-Type": "application/json" };
      if (typeof window !== "undefined") {
        const token = localStorage.getItem("TelCortex_token");
        if (token) headers["Authorization"] = `Bearer ${token}`;
      }
      const res = await fetch(`${API_URL}/api/cdr/demo`, {
        method: "POST",
        headers,
        body: JSON.stringify({ num_records: 220, scenario }),
      });
      const j = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(j.message || "Simulation failed");
      setMsg(`Guided dataset queued (${j.data?.record_count ?? "—"} records · ${scenario}). Agents will populate shortly.`);
      onAfterSimulate();
    } catch (e) {
      setMsg(e instanceof Error ? e.message : "Simulation failed");
    } finally {
      setRunning(false);
    }
  };

  if (!demoMode) return null;

  return (
    <div className="rounded-xl border border-amber-500/25 bg-amber-500/5 px-4 py-3 space-y-3 animate-fade-up">
      <div className="flex flex-wrap items-center gap-2">
        <Clapperboard className="h-4 w-4 text-amber-400 shrink-0" />
        <span className="text-sm font-semibold text-foreground">Demo mode</span>
        <span className="text-[11px] text-muted-foreground">Curated scenarios for judging & walkthroughs</span>
      </div>
      <div className="flex flex-wrap items-end gap-3">
        <label className="flex flex-col gap-1">
          <span className="text-[9px] font-bold uppercase text-muted-foreground">Scenario</span>
          <select
            value={scenario}
            onChange={(e) => setScenario(e.target.value as DemoScenarioId)}
            className="rounded-lg border border-border/50 bg-background/80 text-sm px-2 py-1.5 min-w-[200px]"
          >
            {DEMO_SCENARIOS.map((s) => (
              <option key={s.id} value={s.id}>
                {s.label}
              </option>
            ))}
          </select>
        </label>
        <button
          type="button"
          disabled={running}
          onClick={() => void runSimulation()}
          className="inline-flex items-center gap-2 rounded-lg bg-amber-600/90 hover:bg-amber-600 text-white text-sm font-semibold px-3 py-2 disabled:opacity-50"
        >
          {running ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
          Run guided simulation
        </button>
        <Link
          href="/command-center/copilot"
          className="inline-flex items-center gap-1 text-sm font-medium text-violet-400 hover:text-violet-300 py-2"
        >
          <Sparkles className="h-3.5 w-3.5" />
          Copilot briefing
        </Link>
      </div>
      <p className="text-[11px] text-muted-foreground">
        {DEMO_SCENARIOS.find((s) => s.id === scenario)?.description}
      </p>
      {msg && <p className="text-[11px] text-teal-400/90">{msg}</p>}
      <div className="flex flex-wrap gap-3 pt-1 border-t border-border/30">
        <button
          type="button"
          onClick={() => setDemoMode(false)}
          className="text-[11px] text-muted-foreground hover:text-foreground underline-offset-2 hover:underline"
        >
          Exit demo mode
        </button>
      </div>
    </div>
  );
}
