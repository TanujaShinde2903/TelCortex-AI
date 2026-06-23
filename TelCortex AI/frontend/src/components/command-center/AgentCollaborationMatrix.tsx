"use client";

import { GitBranch, AlertTriangle, ArrowRight } from "lucide-react";
import type {
  MultiAgentOrchestration,
  OrchestrationAgent,
  CollaborationEdge,
} from "@/lib/command-center-types";
import { ORCH_AGENT_SHORT } from "./orchestration-labels";
import ProvenanceTrigger from "./ProvenanceTrigger";

/* ── Orbital SVG diagram ─────────────────────────────────── */
const SVG_W = 280;
const SVG_H = 280;
const CX = SVG_W / 2;
const CY = SVG_H / 2;
const ORBIT_R = 95;
const NODE_R = 22;
const CENTER_R = 28;

function agentColor(a: OrchestrationAgent) {
  if (a.escalation_active) return "#fb923c"; // amber
  if (a.contributing)      return "#2dd4bf"; // teal
  return "#6b7280";                           // gray
}

function agentFill(a: OrchestrationAgent) {
  if (a.escalation_active) return "rgba(251,146,60,0.15)";
  if (a.contributing)      return "rgba(45,212,180,0.12)";
  return "rgba(107,114,128,0.08)";
}

function edgeColor(conf: number) {
  if (conf >= 0.75) return "#2dd4bf";
  if (conf >= 0.5)  return "#fbbf24";
  return "#6b7280";
}

function edgeWidth(conf: number) {
  if (conf >= 0.75) return 2.5;
  if (conf >= 0.5)  return 1.8;
  return 1.2;
}

function getNodePositions(n: number) {
  return Array.from({ length: n }, (_, i) => {
    const angle = -Math.PI / 2 + (2 * Math.PI * i) / n;
    return {
      x: CX + ORBIT_R * Math.cos(angle),
      y: CY + ORBIT_R * Math.sin(angle),
    };
  });
}

function OrbitalMap({
  agents,
  edges,
}: {
  agents: OrchestrationAgent[];
  edges: CollaborationEdge[];
}) {
  const sorted = [...agents].sort((a, b) => a.name.localeCompare(b.name));
  const positions = getNodePositions(sorted.length);
  const idToIdx = Object.fromEntries(sorted.map((a, i) => [a.id, i]));

  return (
    <svg
      viewBox={`0 0 ${SVG_W} ${SVG_H}`}
      className="w-full max-w-[280px] mx-auto"
      aria-label="Agent collaboration orbit diagram"
    >
      {/* Orbit ring */}
      <circle
        cx={CX} cy={CY} r={ORBIT_R}
        fill="none"
        stroke="rgba(255,255,255,0.06)"
        strokeWidth={1}
        strokeDasharray="4 6"
      />

      {/* Collaboration edges */}
      {edges.map((e, i) => {
        const si = idToIdx[e.source];
        const ti = idToIdx[e.target];
        if (si === undefined || ti === undefined) return null;
        const sp = positions[si];
        const tp = positions[ti];
        return (
          <line
            key={i}
            x1={sp.x} y1={sp.y}
            x2={tp.x} y2={tp.y}
            stroke={edgeColor(e.collaboration_confidence)}
            strokeWidth={edgeWidth(e.collaboration_confidence)}
            strokeOpacity={0.6}
            strokeLinecap="round"
          />
        );
      })}

      {/* Center node */}
      <circle cx={CX} cy={CY} r={CENTER_R} fill="rgba(45,212,180,0.10)" stroke="#2dd4bf" strokeWidth={1.5} />
      <text x={CX} y={CY - 4}  textAnchor="middle" fontSize="9.5" fontWeight="800" fill="#2dd4bf" fontFamily="monospace">AI</text>
      <text x={CX} y={CY + 8}  textAnchor="middle" fontSize="7"   fill="rgba(255,255,255,0.4)" fontFamily="sans-serif">unified</text>

      {/* Spoke lines from center to nodes */}
      {sorted.map((a, i) => {
        const p = positions[i];
        const c = agentColor(a);
        // shorten line so it doesn't overlap circles
        const dx = p.x - CX;
        const dy = p.y - CY;
        const dist = Math.sqrt(dx * dx + dy * dy);
        const x1 = CX + (CENTER_R + 2) * (dx / dist);
        const y1 = CY + (CENTER_R + 2) * (dy / dist);
        const x2 = p.x - (NODE_R + 2) * (dx / dist);
        const y2 = p.y - (NODE_R + 2) * (dy / dist);
        return (
          <line
            key={a.id}
            x1={x1} y1={y1} x2={x2} y2={y2}
            stroke={c}
            strokeWidth={0.8}
            strokeOpacity={0.3}
          />
        );
      })}

      {/* Agent nodes */}
      {sorted.map((a, i) => {
        const p = positions[i];
        const c = agentColor(a);
        const fill = agentFill(a);
        const short = ORCH_AGENT_SHORT[a.id] ?? a.id;
        return (
          <g key={a.id}>
            {/* Glow for escalation */}
            {a.escalation_active && (
              <circle cx={p.x} cy={p.y} r={NODE_R + 5}
                fill="none" stroke="#fb923c" strokeWidth={1} strokeOpacity={0.3}
                className="animate-ai-pulse" />
            )}
            <circle cx={p.x} cy={p.y} r={NODE_R} fill={fill} stroke={c} strokeWidth={1.5} />
            <text x={p.x} y={p.y - 3}  textAnchor="middle" fontSize="8" fontWeight="700" fill={c} fontFamily="monospace">
              {short.length > 7 ? short.slice(0, 7) : short}
            </text>
            <text x={p.x} y={p.y + 8}  textAnchor="middle" fontSize="7" fill="rgba(255,255,255,0.4)" fontFamily="sans-serif">
              {a.activity_score.toFixed(0)}
            </text>
            {a.escalation_active && (
              <text x={p.x + NODE_R - 2} y={p.y - NODE_R + 4}
                fontSize="7" fontWeight="800" fill="#fb923c">!</text>
            )}
          </g>
        );
      })}
    </svg>
  );
}

/* ── Lollipop chart for consensus ───────────────────────── */
function LollipopChart({
  perAgent,
  unified,
}: {
  perAgent: Record<string, number>;
  unified: number;
}) {
  const entries = Object.entries(perAgent).sort(([a], [b]) => a.localeCompare(b));
  return (
    <div className="space-y-2">
      {entries.map(([id, c]) => {
        const pct = Math.round(c * 100);
        const color = c >= 0.75 ? "#34d399" : c >= 0.5 ? "#14b8a6" : "#fb923c";
        const short = ORCH_AGENT_SHORT[id] ?? id;
        return (
          <div key={id} className="flex items-center gap-2">
            <span className="text-[9px] font-mono text-muted-foreground w-16 shrink-0 truncate">{short}</span>
            {/* line */}
            <div className="relative flex-1 h-px bg-white/8">
              {/* dot at value position */}
              <div
                className="absolute top-1/2 -translate-y-1/2 h-3 w-3 rounded-full border-2 transition-all duration-500"
                style={{
                  left: `calc(${pct}% - 6px)`,
                  borderColor: color,
                  backgroundColor: color + "33",
                }}
              />
              {/* thin fill from 0 to value */}
              <div
                className="absolute top-0 left-0 h-full rounded-full transition-all duration-500"
                style={{ width: `${pct}%`, backgroundColor: color, opacity: 0.3 }}
              />
            </div>
            <span className="text-[9px] font-mono w-8 text-right shrink-0" style={{ color }}>{pct}%</span>
          </div>
        );
      })}
      {/* Unified confidence marker */}
      <div className="mt-1 pt-1.5 border-t border-white/8 flex items-center justify-between text-[9px]">
        <span className="text-muted-foreground flex items-center gap-0.5">
          Unified decision
          <ProvenanceTrigger id="coordination.unified_consensus" size="xs" />
        </span>
        <span className="font-bold font-mono text-teal-400 text-[13px]">{Math.round(unified * 100)}%</span>
      </div>
    </div>
  );
}

/* ── Main component ──────────────────────────────────────── */
export default function AgentCollaborationMatrix({
  data,
  executiveMode = false,
}: {
  data: MultiAgentOrchestration;
  executiveMode?: boolean;
}) {
  const { agents, collaboration_edges, consensus } = data;
  const edges = executiveMode ? collaboration_edges.slice(0, 4) : collaboration_edges;

  return (
    <section className="glass rounded-xl border border-border/50 overflow-hidden">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border/40 px-4 py-3 bg-card/40">
        <div className="flex items-center gap-2">
          <GitBranch className="h-4 w-4 text-violet-400" />
          <div>
            <h2 className="text-sm font-semibold">AI agent collaboration matrix</h2>
            <p className="text-[10px] text-muted-foreground">Cross-agent signals · escalation handoffs · consensus</p>
          </div>
        </div>
      </div>

      <div className="p-4 space-y-5 max-h-[760px] overflow-y-auto">
        {/* Legend row */}
        <div className="flex flex-wrap gap-3 text-[9px] text-muted-foreground">
          <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-teal-400" /> Contributing</span>
          <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-orange-400" /> Escalating</span>
          <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-gray-500" /> Idle</span>
          <span className="flex items-center gap-1 ml-auto">Node labels = activity score</span>
        </div>

        {/* Orbital diagram */}
        {agents.length > 0 && (
          <OrbitalMap agents={agents} edges={edges} />
        )}

        {/* Edge relationships list */}
        {edges.length > 0 && (
          <div>
            <h3 className="text-[9px] font-bold uppercase tracking-wide text-muted-foreground mb-2">
              Cross-agent intelligence relationships
            </h3>
            <ul className="space-y-2">
              {edges.map((e: CollaborationEdge, i: number) => (
                <li
                  key={`${e.source}-${e.target}-${i}`}
                  className="rounded-lg border border-border/35 bg-card/20 px-3 py-2.5"
                >
                  <div className="flex flex-wrap items-center gap-1.5 mb-1">
                    <span
                      className="text-[10px] font-mono px-1.5 py-0.5 rounded border border-teal-500/25 bg-teal-500/8 text-teal-300/90"
                    >
                      {ORCH_AGENT_SHORT[e.source] ?? e.source}
                    </span>
                    <ArrowRight className="h-3 w-3 text-muted-foreground" />
                    <span
                      className="text-[10px] font-mono px-1.5 py-0.5 rounded border border-violet-500/25 bg-violet-500/8 text-violet-300/90"
                    >
                      {ORCH_AGENT_SHORT[e.target] ?? e.target}
                    </span>
                    <span
                      className="ml-auto text-[9px] font-mono flex items-center gap-0.5"
                      style={{ color: edgeColor(e.collaboration_confidence) }}
                    >
                      {(e.collaboration_confidence * 100).toFixed(0)}%
                      <ProvenanceTrigger id={`coordination.edge.${e.source}.${e.target}`} size="xs" />
                    </span>
                  </div>
                  <p className="text-[12px] font-medium text-foreground/90">{e.relationship}</p>
                  {!executiveMode && (
                    <p className="text-[10px] text-muted-foreground mt-1 leading-snug">{e.rationale}</p>
                  )}
                </li>
              ))}
            </ul>
          </div>
        )}

        {/* Consensus lollipop + divergent */}
        <div className="rounded-xl border border-cyan-500/15 bg-cyan-500/5 p-3 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-[9px] font-bold uppercase tracking-wide text-muted-foreground">
              Agent confidence consensus
            </h3>
            <div className="text-right">
              <p className="text-[9px] text-muted-foreground flex items-center justify-end gap-0.5">
                Agreement
                <ProvenanceTrigger id="coordination.agreement_strength" size="xs" />
              </p>
              <p className="text-sm font-bold font-mono text-teal-400">
                {(consensus.agreement_strength * 100).toFixed(0)}%
              </p>
            </div>
          </div>
          <p className="text-[9px] text-muted-foreground">
            Spread σ={consensus.confidence_spread.toFixed(3)} — lower spread = stronger convergence
          </p>

          {!executiveMode && Object.keys(consensus.per_agent_confidence).length > 0 && (
            <LollipopChart
              perAgent={consensus.per_agent_confidence}
              unified={consensus.unified_decision_confidence}
            />
          )}
          {executiveMode && (
            <div className="flex items-center justify-between text-[11px]">
              <span className="text-muted-foreground flex items-center gap-0.5">
                Unified decision confidence
                <ProvenanceTrigger id="coordination.unified_consensus" size="xs" />
              </span>
              <span className="font-bold font-mono text-teal-400 text-lg">
                {(consensus.unified_decision_confidence * 100).toFixed(0)}%
              </span>
            </div>
          )}

          {consensus.divergent_intelligence.length > 0 && (
            <div className="pt-2 border-t border-border/25 space-y-2">
              <p className="text-[9px] font-bold uppercase text-amber-400 flex items-center gap-1">
                <AlertTriangle className="h-3 w-3" /> Divergent intelligence
              </p>
              {consensus.divergent_intelligence.map((d, i) => (
                <div
                  key={i}
                  className="rounded-md border border-amber-500/20 bg-amber-500/5 px-2 py-1.5 text-[10px] text-amber-100/90"
                >
                  <span className="font-mono text-[9px] text-muted-foreground">
                    {d.agents.map((x) => ORCH_AGENT_SHORT[x] ?? x).join(" ↔ ")}{" "}
                  </span>
                  — {d.note}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
