"use client";

/**
 * PredictionIntelligencePanel
 *
 * Renders the five ML domain predictions (churn, fraud, congestion,
 * revenue leakage, tower failure) inside the AI Command Center.
 *
 * All data comes from the pre-fetched CommandCenterSnapshot  no
 * independent API call or score calculation happens here.
 *
 * Displays per-domain: probability  risk_level  confidence 
 *                       source  model_version  timestamp  validation
 */

import { Brain, CheckCircle2, AlertTriangle, Clock, TrendingUp } from "lucide-react";
import type { DomainPrediction, DomainPredictions } from "@/lib/command-center-types";
import type { TopReason } from "@/lib/prediction-types";

/* ??????????????????? helpers ????????????????????????????????? */

const DOMAIN_META: Record<
  string,
  { label: string; icon: string; accentBg: string; accentBorder: string; accentText: string }
> = {
  churn: {
    label:        "Churn Risk",
    icon:         "??",
    accentBg:     "bg-orange-500/10",
    accentBorder: "border-orange-500/30",
    accentText:   "text-orange-400",
  },
  fraud: {
    label:        "Fraud Risk",
    icon:         "??",
    accentBg:     "bg-red-500/10",
    accentBorder: "border-red-500/30",
    accentText:   "text-red-400",
  },
  congestion: {
    label:        "Congestion",
    icon:         "??",
    accentBg:     "bg-amber-500/10",
    accentBorder: "border-amber-500/30",
    accentText:   "text-amber-400",
  },
  revenue_leakage: {
    label:        "Revenue Leakage",
    icon:         "??",
    accentBg:     "bg-purple-500/10",
    accentBorder: "border-purple-500/30",
    accentText:   "text-purple-400",
  },
  tower_failure: {
    label:        "Tower Failure",
    icon:         "??",
    accentBg:     "bg-rose-500/10",
    accentBorder: "border-rose-500/30",
    accentText:   "text-rose-400",
  },
};

const RISK_COLOR: Record<string, string> = {
  LOW:      "text-emerald-400",
  MEDIUM:   "text-amber-400",
  HIGH:     "text-orange-400",
  CRITICAL: "text-red-400",
};

function riskColor(level: string) {
  return RISK_COLOR[level?.toUpperCase()] ?? "text-muted-foreground";
}

function probBar(prob: number, accentBg: string) {
  const w = Math.min(100, Math.round(prob * 100));
  const fill =
    w >= 70 ? "bg-red-500"
    : w >= 45 ? "bg-amber-500"
    : "bg-emerald-500";
  return (
    <div className={`h-1.5 w-full rounded-full overflow-hidden ${accentBg}`}>
      <div
        className={`h-full rounded-full transition-all duration-700 ${fill}`}
        style={{ width: `${w}%` }}
      />
    </div>
  );
}

function fmtTs(ts: string | undefined) {
  if (!ts) return "";
  try {
    return new Date(ts).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
  } catch {
    return ts;
  }
}

/* ??????????????????? single domain card ?????????????????????? */

function DomainCard({ domain, pred }: { domain: string; pred: DomainPrediction }) {
  const meta   = DOMAIN_META[domain] ?? DOMAIN_META.churn;
  const pct    = Math.round((pred.probability ?? 0) * 100);
  const valid  = pred.validation?.validated ?? false;
  const unavail = pred.status === "unavailable" || pred.source === "Unavailable";

  // SHAP top_reasons — only populated for churn domain
  const shapReasons: TopReason[] = Array.isArray(pred.details?.top_reasons)
    ? (pred.details!.top_reasons as TopReason[])
    : [];

  return (
    <div
      className={`rounded-xl border ${meta.accentBorder} ${meta.accentBg} p-3 flex flex-col gap-2 min-w-0`}
    >
      {/* ?? header ?? */}
      <div className="flex items-center justify-between gap-1">
        <div className="flex items-center gap-1.5">
          <span className="text-base leading-none">{meta.icon}</span>
          <span className="text-[10px] font-bold uppercase tracking-wide text-muted-foreground">
            {meta.label}
          </span>
        </div>
        {unavail ? (
          <span className="text-[9px] text-muted-foreground/60 italic">no model</span>
        ) : valid ? (
          <CheckCircle2 className="h-3 w-3 text-emerald-400 shrink-0" />
        ) : (
          <AlertTriangle className="h-3 w-3 text-amber-400 shrink-0" />
        )}
      </div>

      {/* ?? probability ?? */}
      <div className="flex items-end gap-2">
        <span className={`text-2xl font-extrabold tabular-nums leading-none ${meta.accentText}`}>
          {pct}<span className="text-xs font-semibold">%</span>
        </span>
        <span className={`text-[11px] font-bold uppercase pb-0.5 ${riskColor(pred.risk_level)}`}>
          {pred.risk_level ?? ""}
        </span>
      </div>

      {/* ?? probability bar ?? */}
      {probBar(pred.probability ?? 0, "bg-card/30")}

      {/* ?? meta grid ?? */}
      <div className="grid grid-cols-2 gap-x-2 gap-y-1 mt-0.5">
        <div>
          <p className="text-[8px] uppercase text-muted-foreground font-bold">Source</p>
          <p className="text-[10px] font-semibold text-foreground/90 truncate">{pred.source ?? ""}</p>
        </div>
        <div>
          <p className="text-[8px] uppercase text-muted-foreground font-bold">Confidence</p>
          <p className="text-[10px] font-semibold text-foreground/90 tabular-nums">
            {pred.confidence ?? 0}%
          </p>
        </div>
        <div>
          <p className="text-[8px] uppercase text-muted-foreground font-bold">Model</p>
          <p className="text-[10px] font-semibold text-foreground/90 truncate">
            {pred.model_version ?? ""}
          </p>
        </div>
        <div>
          <p className="text-[8px] uppercase text-muted-foreground font-bold">Status</p>
          <p className={`text-[10px] font-semibold truncate ${
            pred.status === "ok"
              ? "text-emerald-400"
              : pred.status === "fallback"
              ? "text-amber-400"
              : "text-red-400"
          }`}>
            {pred.status ?? ""}
          </p>
        </div>
      </div>

      {/* ?? SHAP impact bars (churn)  else text bullets ?? */}
      {(domain === "churn" || domain === "congestion") && shapReasons.length > 0 ? (
        <div className="space-y-1 mt-0.5">
          <p className="text-[8px] uppercase text-muted-foreground font-bold flex items-center gap-1">
            <TrendingUp className="h-2.5 w-2.5" /> SHAP top reasons
          </p>
          {shapReasons.slice(0, 4).map((r, i) => (
            <div key={i} className="flex items-center gap-1.5">
              <span
                className="text-[9px] text-foreground/75 truncate"
                style={{ minWidth: "5rem", maxWidth: "5rem" }}
                title={r.feature}
              >
                {r.feature.replace(/_/g, " ")}
              </span>
              <div className="flex-1 h-1 rounded-full bg-white/10 overflow-hidden">
                <div
                  className={`h-full rounded-full transition-all duration-500 ${meta.accentText.replace("text-", "bg-")}`}
                  style={{ width: `${r.impact}%` }}
                />
              </div>
              <span className={`text-[9px] tabular-nums font-semibold ${meta.accentText} w-6 text-right`}>
                {r.impact}%
              </span>
            </div>
          ))}
        </div>
      ) : pred.drivers && pred.drivers.length > 0 ? (
        <ul className="space-y-0.5 mt-0.5">
          {pred.drivers.slice(0, 3).map((d, i) => (
            <li
              key={i}
              className="text-[9px] text-muted-foreground leading-tight flex gap-1"
            >
              <span className={`shrink-0 ${meta.accentText}`}></span>
              {d}
            </li>
          ))}
        </ul>
      ) : null}

      {/* ?? timestamp ?? */}
      <div className="flex items-center gap-1 mt-auto pt-1 border-t border-border/20">
        <Clock className="h-2.5 w-2.5 text-muted-foreground/50 shrink-0" />
        <span className="text-[8.5px] text-muted-foreground/60 tabular-nums">
          {fmtTs(pred.timestamp)}
        </span>
      </div>
    </div>
  );
}

/* ??????????????????? main panel ?????????????????????????????? */

const DOMAIN_ORDER: (keyof DomainPredictions)[] = [
  "churn",
  "fraud",
  "congestion",
  "revenue_leakage",
  "tower_failure",
];

export default function PredictionIntelligencePanel({
  predictions,
}: {
  predictions: DomainPredictions | undefined;
}) {
  if (!predictions) return null;

  const entries = DOMAIN_ORDER.filter((k) => predictions[k]);
  if (entries.length === 0) return null;

  const validatedCount = entries.filter(
    (k) => predictions[k]?.validation?.validated
  ).length;
  const activeCount = entries.filter(
    (k) => predictions[k]?.status === "ok" || predictions[k]?.status === "fallback"
  ).length;

  return (
    <section className="glass rounded-xl border border-border/50 overflow-hidden">
      {/* ?? header ?? */}
      <div className="flex items-center justify-between gap-2 border-b border-border/40 px-4 py-3 bg-card/40">
        <div className="flex items-center gap-2">
          <Brain className="h-4 w-4 text-violet-400" />
          <h2 className="text-sm font-semibold">ML prediction intelligence</h2>
          <span className="rounded-full border border-violet-500/30 bg-violet-500/10 px-2 py-0.5 text-[9px] font-bold text-violet-400 uppercase tracking-wide">
            PredictionService
          </span>
        </div>
        <div className="flex items-center gap-3">
          <span className="text-[10px] text-muted-foreground">
            <span className="font-bold text-emerald-400">{validatedCount}</span>/{entries.length} validated
          </span>
          <span className="text-[10px] text-muted-foreground">
            <span className="font-bold text-foreground">{activeCount}</span> active models
          </span>
        </div>
      </div>

      {/* ?? cards grid ?? */}
      <div className="p-4 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        {entries.map((domain) => {
          const pred = predictions[domain];
          if (!pred) return null;
          return <DomainCard key={domain} domain={domain} pred={pred} />;
        })}
      </div>

      {/* ?? footer note ?? */}
      <div className="px-4 pb-3 flex items-center gap-1.5">
        <CheckCircle2 className="h-3 w-3 text-emerald-400/70 shrink-0" />
        <p className="text-[9px] text-muted-foreground/60">
          All scores sourced exclusively from{" "}
          <span className="font-semibold text-violet-400">PredictionService</span> and
          validated by{" "}
          <span className="font-semibold text-teal-400">ValidationService</span>.
          No independent calculations performed in the Command Center.
        </p>
      </div>
    </section>
  );
}
