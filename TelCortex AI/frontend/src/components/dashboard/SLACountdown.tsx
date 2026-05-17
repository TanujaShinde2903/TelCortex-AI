"use client";

import { useEffect, useState } from "react";
import { Clock, AlertTriangle, CheckCircle2 } from "lucide-react";

interface SLACountdownProps {
  createdAt: string;
  acknowledgedAt?: string | null;
  resolvedAt?: string | null;
  priority: string;
  slaTargets?: { mtta_minutes: number; mttr_minutes: number };
  compact?: boolean;
}

const DEFAULT_TARGETS: Record<string, { mtta: number; mttr: number }> = {
  P1: { mtta: 5, mttr: 120 },
  P2: { mtta: 15, mttr: 240 },
  P3: { mtta: 60, mttr: 480 },
  P4: { mtta: 120, mttr: 1440 },
};

function formatMinutes(mins: number): string {
  const absMins = Math.abs(mins);
  if (absMins < 60) return `${Math.round(absMins)}m`;
  const hours = Math.floor(absMins / 60);
  const remMins = Math.round(absMins % 60);
  return remMins > 0 ? `${hours}h ${remMins}m` : `${hours}h`;
}

export default function SLACountdown({
  createdAt,
  acknowledgedAt,
  resolvedAt,
  priority,
  slaTargets,
  compact = false,
}: SLACountdownProps) {
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    if (resolvedAt) return;
    const interval = setInterval(() => setNow(Date.now()), 30000);
    return () => clearInterval(interval);
  }, [resolvedAt]);

  const targets = slaTargets
    ? { mtta: slaTargets.mtta_minutes, mttr: slaTargets.mttr_minutes }
    : DEFAULT_TARGETS[(priority || "P3").toUpperCase()] || DEFAULT_TARGETS.P3;

  const createdMs = new Date(createdAt).getTime();

  if (resolvedAt) {
    const mttr = (new Date(resolvedAt).getTime() - createdMs) / 60000;
    const breached = mttr > targets.mttr;
    return (
      <span className={`inline-flex items-center gap-1 text-[10px] font-semibold ${breached ? "text-red-400" : "text-emerald-400"}`}>
        <CheckCircle2 className="h-3 w-3" />
        Resolved in {formatMinutes(mttr)}
        {breached && <span className="text-red-400/80">· SLA breached</span>}
      </span>
    );
  }

  const elapsedMin = (now - createdMs) / 60000;
  const targetMin = acknowledgedAt ? targets.mttr : targets.mtta;
  const remaining = targetMin - elapsedMin;
  const isBreached = remaining < 0;
  const isAtRisk = !isBreached && remaining < targetMin * 0.25;

  const phase = acknowledgedAt ? "MTTR" : "MTTA";
  const colorClass = isBreached
    ? "text-red-400"
    : isAtRisk
    ? "text-amber-400"
    : "text-emerald-400";

  const Icon = isBreached ? AlertTriangle : Clock;

  if (compact) {
    return (
      <span className={`inline-flex items-center gap-1 text-[10px] font-semibold ${colorClass}`}>
        <Icon className="h-3 w-3" />
        {isBreached ? `+${formatMinutes(Math.abs(remaining))}` : formatMinutes(remaining)}
      </span>
    );
  }

  return (
    <span className={`inline-flex items-center gap-1 text-[10px] font-semibold ${colorClass}`}>
      <Icon className="h-3 w-3" />
      {phase}: {isBreached ? `${formatMinutes(Math.abs(remaining))} over SLA` : `${formatMinutes(remaining)} left`}
    </span>
  );
}
