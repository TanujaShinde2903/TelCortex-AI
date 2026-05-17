"use client";

import React, { useEffect, useCallback } from "react";
import {
  X,
  ChevronLeft,
  ChevronRight,
  Bot,
  ShieldAlert,
  Radio,
  Wallet,
  Gauge,
  TrendingDown,
  Upload,
  BrainCircuit,
  AlertTriangle,
  Ticket,
  Zap,
  Truck,
  AlertCircle,
  BarChart2,
  Sparkles,
  CheckCircle2,
  ArrowRight,
  Activity,
  GitBranch,
  TrendingUp,
  Users,
  FileText,
  LineChart,
  ClipboardList,
  MessageSquare,
  Search,
  Map,
  Settings,
  Network,
} from "lucide-react";

/* ─────────────────────────────────────────────────────────── */
/*  Slide data                                                 */
/* ─────────────────────────────────────────────────────────── */
const SLIDES = [
  /* 1 — Welcome */
  {
    title: "Welcome to TelCortex AI",
    subtitle: "Your autonomous telecom intelligence platform",
    content: "welcome" as const,
  },
  /* 2 — The Problem */
  {
    title: "The Problem It Solves",
    subtitle: "Telecom networks generate millions of call records every hour",
    content: "problem" as const,
  },
  /* 3 — Intelligence Lifecycle */
  {
    title: "Intelligence Lifecycle",
    subtitle: "The 7-stage autonomous intelligence pipeline",
    content: "lifecycle" as const,
  },
  /* 4 — Data Flow */
  {
    title: "How Data Flows",
    subtitle: "From raw CDRs to automated actions in seconds",
    content: "flow" as const,
  },
  /* 4 — AI Agents */
  {
    title: "Meet the AI Agents",
    subtitle: "5 specialized agents working 24/7 in parallel",
    content: "agents" as const,
  },
  /* 5 — Command Center */
  {
    title: "AI Command Center",
    subtitle: "Your single pane of glass for network intelligence",
    content: "commandcenter" as const,
  },
  /* 6 — Analytics & NOC Scorecard */
  {
    title: "Analytics & NOC Scorecard",
    subtitle: "Performance insights, SLA monitoring, and agent health",
    content: "analytics" as const,
  },
  /* 7 — TelCortex Query & Chatbot */
  {
    title: "TelCortex Query & Chatbot",
    subtitle: "Natural language intelligence — ask anything about your network",
    content: "nlquery" as const,
  },
  /* 8 — Work Queue */
  {
    title: "Work Queue Walkthrough",
    subtitle: "From alert to resolved — the automated pipeline",
    content: "workqueue" as const,
  },
  /* 9 — Quick Start */
  {
    title: "Quick Start Tips",
    subtitle: "Get the most out of TelCortex AI in 5 steps",
    content: "quickstart" as const,
  },
];

const TOTAL = SLIDES.length;
const AUTO_MS = 6000;

/* ─────────────────────────────────────────────────────────── */
/*  Slide content renderers                                    */
/* ─────────────────────────────────────────────────────────── */

function SlideWelcome() {
  return (
    <div className="flex flex-col items-center gap-6 text-center">
      <div className="relative">
        <div className="flex h-20 w-20 items-center justify-center rounded-2xl bg-gradient-to-br from-teal-500/25 to-violet-500/15 border border-teal-500/30">
          <Bot className="h-10 w-10 text-teal-400" />
        </div>
        <span className="absolute -top-1 -right-1 flex h-3 w-3">
          <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-teal-400 opacity-75" />
          <span className="relative inline-flex rounded-full h-3 w-3 bg-teal-400" />
        </span>
      </div>
      <p className="text-[13px] text-muted-foreground max-w-md leading-relaxed">
        TelCortex AI is an <span className="font-semibold text-foreground">autonomous multi-agent platform</span> that
        monitors your telecom network in real time, detects fraud and anomalies, prevents revenue loss,
        and automatically creates tickets, actions, and field dispatches — all without manual intervention.
      </p>
      <div className="grid grid-cols-3 gap-3 w-full max-w-md mt-2">
        {[
          { Icon: ShieldAlert, label: "Fraud detection", color: "text-red-400", bg: "bg-red-500/10 border-red-500/20" },
          { Icon: BrainCircuit, label: "AI orchestration", color: "text-teal-400", bg: "bg-teal-500/10 border-teal-500/20" },
          { Icon: Zap, label: "Instant actions", color: "text-amber-400", bg: "bg-amber-500/10 border-amber-500/20" },
        ].map(({ Icon, label, color, bg }) => (
          <div key={label} className={`rounded-xl border ${bg} px-3 py-3 flex flex-col items-center gap-1.5`}>
            <Icon className={`h-5 w-5 ${color}`} />
            <span className="text-[10px] font-semibold text-foreground/80 text-center">{label}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

function SlideProblem() {
  const risks = [
    { Icon: ShieldAlert, label: "SIM card fraud",        color: "text-red-400",     bg: "bg-red-500/10 border-red-500/20"     },
    { Icon: Radio,       label: "Tower anomalies",       color: "text-orange-400",  bg: "bg-orange-500/10 border-orange-500/20" },
    { Icon: Wallet,      label: "Revenue leakage",       color: "text-amber-400",   bg: "bg-amber-500/10 border-amber-500/20"  },
    { Icon: Gauge,       label: "QoS degradation",       color: "text-cyan-400",    bg: "bg-cyan-500/10 border-cyan-500/20"    },
    { Icon: TrendingDown,label: "Subscriber churn",      color: "text-violet-400",  bg: "bg-violet-500/10 border-violet-500/20" },
  ];
  return (
    <div className="flex flex-col gap-5">
      <div className="rounded-xl border border-border/35 bg-card/20 px-4 py-3 flex items-start gap-3">
        <FileText className="h-5 w-5 text-teal-400 shrink-0 mt-0.5" />
        <div>
          <p className="text-[12px] font-semibold text-foreground">What is a CDR?</p>
          <p className="text-[11px] text-muted-foreground mt-0.5 leading-relaxed">
            A <span className="text-foreground font-medium">Call Detail Record</span> is a log entry for every call,
            SMS, or data session — containing caller, duration, location, signal strength, and billing data.
            A telco generates <span className="font-medium text-teal-400">millions per day</span>.
          </p>
        </div>
      </div>
      <div>
        <p className="text-[10px] font-bold uppercase tracking-wider text-muted-foreground mb-2">5 risks TelCortex AI catches automatically</p>
        <div className="grid grid-cols-5 gap-2">
          {risks.map(({ Icon, label, color, bg }) => (
            <div key={label} className={`rounded-xl border ${bg} p-2.5 flex flex-col items-center gap-1.5 text-center`}>
              <Icon className={`h-5 w-5 ${color}`} />
              <span className="text-[9px] font-semibold text-foreground/80 leading-tight">{label}</span>
            </div>
          ))}
        </div>
      </div>
      <div className="rounded-lg border border-emerald-500/25 bg-emerald-500/5 px-3 py-2 text-[11px] text-muted-foreground">
        Without AI: analysts review records <span className="font-semibold text-foreground">hours later</span>.
        With TelCortex AI: detection in <span className="font-semibold text-emerald-400">under 5 seconds</span>.
      </div>
    </div>
  );
}

function SlideLifecycle() {
  const stages = [
    {
      n: 1,
      label: "Detect",
      desc: "AI agents scan CDRs in real time and flag anomalies",
      Icon: AlertTriangle,
      color: "text-red-400",
      bg: "bg-red-500/10 border-red-500/25",
    },
    {
      n: 2,
      label: "Forecast",
      desc: "Predictive models estimate escalation probability",
      Icon: Activity,
      color: "text-cyan-400",
      bg: "bg-cyan-500/10 border-cyan-500/25",
    },
    {
      n: 3,
      label: "Coordinate",
      desc: "Agents negotiate and align on a unified decision",
      Icon: GitBranch,
      color: "text-violet-400",
      bg: "bg-violet-500/10 border-violet-500/25",
    },
    {
      n: 4,
      label: "Impact",
      desc: "Business and financial exposure is quantified",
      Icon: TrendingUp,
      color: "text-amber-400",
      bg: "bg-amber-500/10 border-amber-500/25",
    },
    {
      n: 5,
      label: "Recover",
      desc: "Actions and field dispatches are triggered automatically",
      Icon: Zap,
      color: "text-orange-400",
      bg: "bg-orange-500/10 border-orange-500/25",
    },
    {
      n: 6,
      label: "Copilot",
      desc: "Executive AI Copilot answers leadership questions",
      Icon: Sparkles,
      color: "text-teal-400",
      bg: "bg-teal-500/10 border-teal-500/25",
    },
    {
      n: 7,
      label: "Brief",
      desc: "One-click export of the full operational briefing",
      Icon: FileText,
      color: "text-emerald-400",
      bg: "bg-emerald-500/10 border-emerald-500/25",
    },
  ];

  return (
    <div className="flex flex-col gap-3">
      <p className="text-[11px] text-muted-foreground leading-relaxed">
        Every CDR that enters the platform flows through this <span className="font-semibold text-foreground">7-stage pipeline</span> — fully autonomous, with humans in the loop at any stage they choose to intervene.
      </p>
      <div className="space-y-2">
        {stages.map(({ n, label, desc, Icon, color, bg }, i) => (
          <div key={n} className="flex items-center gap-3">
            {/* Stage card */}
            <div className={`flex-1 rounded-xl border ${bg} px-3 py-2.5 flex items-center gap-3`}>
              <span className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full border ${bg} text-[10px] font-black font-mono ${color}`}>
                {n}
              </span>
              <Icon className={`h-4 w-4 shrink-0 ${color}`} />
              <div className="flex-1 min-w-0">
                <span className={`text-[11px] font-bold ${color}`}>{label}</span>
                <span className="text-[10px] text-muted-foreground ml-2">{desc}</span>
              </div>
            </div>
            {/* Arrow connector */}
            {i < stages.length - 1 && (
              <ArrowRight className="h-3 w-3 text-muted-foreground/30 shrink-0 hidden sm:block rotate-90" />
            )}
          </div>
        ))}
      </div>
    </div>
  );
}

function SlideFlow() {
  const steps = [
    { Icon: Upload,       label: "CDR Upload",   sub: "CSV / live feed",      color: "text-teal-400",   bg: "bg-teal-500/10   border-teal-500/25"   },
    { Icon: BrainCircuit, label: "AI Agents",    sub: "5 agents in parallel", color: "text-violet-400", bg: "bg-violet-500/10 border-violet-500/25" },
    { Icon: AlertCircle,  label: "Alerts",       sub: "Critical findings",    color: "text-red-400",    bg: "bg-red-500/10    border-red-500/25"    },
    { Icon: Ticket,       label: "Tickets",      sub: "Auto-created",         color: "text-amber-400",  bg: "bg-amber-500/10  border-amber-500/25"  },
    { Icon: Zap,          label: "Actions",      sub: "Block SIM / reroute",  color: "text-orange-400", bg: "bg-orange-500/10 border-orange-500/25" },
    { Icon: Truck,        label: "Field Dispatch", sub: "Assign technician",  color: "text-cyan-400",   bg: "bg-cyan-500/10   border-cyan-500/25"   },
  ];
  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between gap-1 flex-wrap">
        {steps.map(({ Icon, label, sub, color, bg }, i) => (
          <React.Fragment key={label}>
            <div className={`rounded-xl border ${bg} p-3 flex flex-col items-center gap-1.5 text-center flex-1 min-w-[70px]`}>
              <div className={`flex h-8 w-8 items-center justify-center rounded-lg bg-muted/20`}>
                <Icon className={`h-4 w-4 ${color}`} />
              </div>
              <span className="text-[10px] font-bold text-foreground/90">{label}</span>
              <span className="text-[8px] text-muted-foreground leading-tight">{sub}</span>
            </div>
            {i < steps.length - 1 && (
              <ArrowRight className="h-3.5 w-3.5 text-muted-foreground/40 shrink-0 hidden sm:block" />
            )}
          </React.Fragment>
        ))}
      </div>
      <div className="rounded-lg border border-teal-500/20 bg-teal-500/5 px-3 py-2.5 text-[11px] text-muted-foreground leading-relaxed">
        The orchestrator routes each CDR to relevant agents simultaneously. Results are correlated, and
        the platform <span className="text-teal-400 font-semibold">automatically takes action</span> — no human needed for routine cases.
      </div>
    </div>
  );
}

function SlideAgents() {
  const agents = [
    { Icon: ShieldAlert,  name: "Fraud Detection",   role: "Flags suspicious call patterns, rapid sequential calls, and premium-rate fraud", color: "text-red-400",    bg: "bg-red-500/8    border-red-500/20"    },
    { Icon: Radio,        name: "Network Anomaly",   role: "Detects tower failures, signal drops, and RAN congestion in real time",          color: "text-orange-400", bg: "bg-orange-500/8 border-orange-500/20" },
    { Icon: Wallet,       name: "Revenue Leakage",   role: "Catches unbilled events, billing gaps, and data usage discrepancies",            color: "text-amber-400",  bg: "bg-amber-500/8  border-amber-500/20"  },
    { Icon: Gauge,        name: "QoS Monitor",       role: "Tracks call quality, packet loss, latency, and data throughput per cell",        color: "text-cyan-400",   bg: "bg-cyan-500/8   border-cyan-500/20"   },
    { Icon: TrendingDown, name: "Churn Prediction",  role: "Identifies subscribers at risk of leaving based on experience patterns",        color: "text-violet-400", bg: "bg-violet-500/8 border-violet-500/20" },
  ];
  return (
    <div className="space-y-2.5">
      {agents.map(({ Icon, name, role, color, bg }) => (
        <div key={name} className={`rounded-xl border ${bg} px-3 py-2.5 flex items-start gap-3`}>
          <div className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-muted/20`}>
            <Icon className={`h-4 w-4 ${color}`} />
          </div>
          <div>
            <p className="text-[12px] font-semibold text-foreground">{name}</p>
            <p className="text-[10px] text-muted-foreground mt-0.5 leading-snug">{role}</p>
          </div>
        </div>
      ))}
    </div>
  );
}

function SlideCommandCenter() {
  const steps = [
    { num: 1, label: "Detection",     desc: "Live correlated incidents + risk score",    Icon: AlertTriangle, color: "text-red-400",    border: "border-red-500/30",    bg: "bg-red-500/8"    },
    { num: 2, label: "Forecast",      desc: "Predictive escalations with probability %", Icon: Activity,      color: "text-cyan-400",   border: "border-cyan-500/30",   bg: "bg-cyan-500/8"   },
    { num: 3, label: "Coordination",  desc: "Multi-agent collaboration + AI briefing",   Icon: GitBranch,     color: "text-violet-400", border: "border-violet-500/30", bg: "bg-violet-500/8" },
    { num: 4, label: "Simulation",    desc: "Business impact + financial exposure",       Icon: TrendingUp,    color: "text-amber-400",  border: "border-amber-500/30",  bg: "bg-amber-500/8"  },
  ];
  return (
    <div className="flex flex-col gap-4">
      <p className="text-[11px] text-muted-foreground leading-relaxed">
        The <span className="font-semibold text-foreground">AI Command Center</span> is a single-page dashboard
        with 4 interactive sections. Click a section card to view its data — the page does not scroll endlessly.
      </p>
      <div className="grid grid-cols-2 gap-2.5">
        {steps.map(({ num, label, desc, Icon, color, border, bg }) => (
          <div key={num} className={`rounded-xl border ${border} ${bg} p-3`}>
            <div className="flex items-center gap-2 mb-1.5">
              <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-lg bg-muted/30 text-[10px] font-bold font-mono text-muted-foreground">{num}</span>
              <Icon className={`h-4 w-4 ${color}`} />
              <span className={`text-[11px] font-bold ${color}`}>{label}</span>
            </div>
            <p className="text-[10px] text-muted-foreground leading-snug">{desc}</p>
          </div>
        ))}
      </div>
      <div className="rounded-lg border border-violet-500/20 bg-violet-500/5 px-3 py-2 text-[11px] text-muted-foreground">
        Tip: use <span className="font-semibold text-violet-400">Executive AI Copilot</span> to get a plain-English narrative of the current situation.
      </div>
    </div>
  );
}

function SlideWorkQueue() {
  const queue = [
    { Icon: AlertCircle, label: "Alert raised",        detail: "AI agent detects anomaly",           color: "text-red-400",    bg: "bg-red-500/8    border-red-500/20"    },
    { Icon: Ticket,      label: "Ticket auto-created", detail: "Assigned to correct team",           color: "text-amber-400",  bg: "bg-amber-500/8  border-amber-500/20"  },
    { Icon: Zap,         label: "Action triggered",    detail: "Block SIM, reroute traffic, notify", color: "text-orange-400", bg: "bg-orange-500/8 border-orange-500/25" },
    { Icon: Truck,       label: "Field dispatch",      detail: "Technician assigned to tower",       color: "text-cyan-400",   bg: "bg-cyan-500/8   border-cyan-500/20"   },
  ];
  return (
    <div className="flex flex-col gap-3">
      <p className="text-[11px] text-muted-foreground">
        The sidebar <span className="font-semibold text-foreground">Work Queue</span> gives you a live view of the automated pipeline. Every step below happens automatically — you can also act manually at any stage.
      </p>
      {queue.map(({ Icon, label, detail, color, bg }, i) => (
        <React.Fragment key={label}>
          <div className={`rounded-xl border ${bg} px-3 py-2.5 flex items-center gap-3`}>
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-muted/20">
              <Icon className={`h-4 w-4 ${color}`} />
            </div>
            <div className="flex-1 min-w-0">
              <p className="text-[12px] font-semibold text-foreground">{label}</p>
              <p className="text-[10px] text-muted-foreground">{detail}</p>
            </div>
            <span className={`text-[10px] font-bold font-mono ${color}`}>0{i + 1}</span>
          </div>
          {i < queue.length - 1 && (
            <div className="flex justify-center">
              <div className="h-4 w-px bg-border/40" />
            </div>
          )}
        </React.Fragment>
      ))}
    </div>
  );
}

function SlideQuickStart() {
  const tips = [
    {
      step: "01",
      Icon: Upload,
      title: "Upload CDR data",
      desc: 'Go to Dashboard → click "Upload CDRs" or "Load Demo". The 5 AI agents begin processing immediately — alerts appear within seconds.',
      color: "text-teal-400",
      bg: "bg-teal-500/8 border-teal-500/25",
    },
    {
      step: "02",
      Icon: BrainCircuit,
      title: "Open the AI Command Center",
      desc: "Click 'AI Command Center' in the sidebar. Explore Detection, Forecasts, Agent Collaboration, and Business Impact sections interactively.",
      color: "text-violet-400",
      bg: "bg-violet-500/8 border-violet-500/25",
    },
    {
      step: "03",
      Icon: Sparkles,
      title: "Ask the Executive Copilot",
      desc: "Click 'Executive Copilot' for a conversational AI briefing. Ask 'What is the biggest risk right now?' and get a plain-English executive summary.",
      color: "text-amber-400",
      bg: "bg-amber-500/8 border-amber-500/25",
    },
    {
      step: "04",
      Icon: CheckCircle2,
      title: "Review the Work Queue",
      desc: "Check Alerts, Tickets, Actions, and Field Dispatch in the sidebar to monitor automated resolutions and manually intervene if needed.",
      color: "text-emerald-400",
      bg: "bg-emerald-500/8 border-emerald-500/25",
    },
    {
      step: "05",
      Icon: Search,
      title: "Query & Analyse",
      desc: "Use TelCortex Query for natural-language data questions, Analytics for SLA & metric trends, and NOC Scorecard to monitor agent health.",
      color: "text-cyan-400",
      bg: "bg-cyan-500/8 border-cyan-500/25",
    },
  ];
  return (
    <div className="space-y-2.5">
      {tips.map(({ step, Icon, title, desc, color, bg }) => (
        <div key={step} className={`rounded-xl border ${bg} px-3 py-2.5 flex items-start gap-3`}>
          <span className={`text-[11px] font-black font-mono ${color} shrink-0 w-6`}>{step}</span>
          <Icon className={`h-4 w-4 ${color} shrink-0 mt-0.5`} />
          <div>
            <p className="text-[12px] font-semibold text-foreground">{title}</p>
            <p className="text-[10px] text-muted-foreground mt-0.5 leading-snug">{desc}</p>
          </div>
        </div>
      ))}
    </div>
  );
}

function SlideAnalytics() {
  const analyticsFeatures = [
    { Icon: LineChart,     label: "Metrics Charts",    desc: "Recharts visualisations for calls, data, signal quality, and revenue with custom time-range selector", color: "text-teal-400",    bg: "bg-teal-500/8    border-teal-500/20"    },
    { Icon: ClipboardList, label: "SLA Report",        desc: "SLA performance trends, breach countdown timers, and compliance status per domain",                   color: "text-amber-400",  bg: "bg-amber-500/8  border-amber-500/20"  },
    { Icon: Activity,      label: "NOC Scorecard",     desc: "Live agent health, accuracy scores, configuration editor, and per-agent health & query probes",        color: "text-violet-400", bg: "bg-violet-500/8 border-violet-500/20" },
    { Icon: Users,         label: "Retention Card",    desc: "Subscriber retention statistics, at-risk segments, and data retention / cleanup controls",             color: "text-cyan-400",   bg: "bg-cyan-500/8   border-cyan-500/20"   },
    { Icon: Map,           label: "Tower Map",         desc: "Interactive Leaflet map of all cell towers with live status overlays and auto-fit viewport",           color: "text-orange-400", bg: "bg-orange-500/8 border-orange-500/25" },
  ];
  return (
    <div className="flex flex-col gap-3">
      <p className="text-[11px] text-muted-foreground leading-relaxed">
        The <span className="font-semibold text-foreground">Analytics</span> and <span className="font-semibold text-foreground">NOC Scorecard</span> pages give you deep visibility into network performance, SLA compliance, and AI agent health — all in real time.
      </p>
      <div className="space-y-2">
        {analyticsFeatures.map(({ Icon, label, desc, color, bg }) => (
          <div key={label} className={`rounded-xl border ${bg} px-3 py-2.5 flex items-start gap-3`}>
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-muted/20">
              <Icon className={`h-4 w-4 ${color}`} />
            </div>
            <div>
              <p className="text-[12px] font-semibold text-foreground">{label}</p>
              <p className="text-[10px] text-muted-foreground mt-0.5 leading-snug">{desc}</p>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

function SlideNLQuery() {
  const features = [
    {
      Icon: Search,
      label: "TelCortex Query",
      route: "/query",
      desc: "Type any plain-English question — 'Which towers had the most anomalies today?' — and get instant structured answers with data from the backend.",
      color: "text-teal-400",
      bg: "bg-teal-500/8 border-teal-500/20",
    },
    {
      Icon: MessageSquare,
      label: "Customer Chatbot",
      route: "/chatbot",
      desc: "Always-visible floating chat widget. Handles subscriber queries, escalates to a real ticket with one click via /api/chatbot/escalate.",
      color: "text-violet-400",
      bg: "bg-violet-500/8 border-violet-500/20",
    },
    {
      Icon: Network,
      label: "Simulation",
      route: "/sim",
      desc: "Trigger synthetic CDR scenarios to stress-test agents, validate thresholds, and demo detection capabilities in a safe sandbox.",
      color: "text-orange-400",
      bg: "bg-orange-500/8 border-orange-500/25",
    },
    {
      Icon: Settings,
      label: "Settings",
      route: "/settings",
      desc: "Configure notification preferences, dark/light theme, sound alerts, and platform-level options.",
      color: "text-muted-foreground",
      bg: "bg-muted/8 border-border/30",
    },
  ];
  return (
    <div className="flex flex-col gap-3">
      <p className="text-[11px] text-muted-foreground leading-relaxed">
        Beyond the core work queue, TelCortex AI provides conversational interfaces and sandboxed simulation tools to maximise operator productivity.
      </p>
      <div className="space-y-2.5">
        {features.map(({ Icon, label, route, desc, color, bg }) => (
          <div key={label} className={`rounded-xl border ${bg} px-3 py-2.5 flex items-start gap-3`}>
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-muted/20">
              <Icon className={`h-4 w-4 ${color}`} />
            </div>
            <div className="flex-1 min-w-0">
              <div className="flex items-center gap-2">
                <p className="text-[12px] font-semibold text-foreground">{label}</p>
                <span className={`text-[9px] font-mono ${color} opacity-70`}>{route}</span>
              </div>
              <p className="text-[10px] text-muted-foreground mt-0.5 leading-snug">{desc}</p>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

const SLIDE_RENDERERS: Record<string, () => React.ReactElement> = {
  welcome:       SlideWelcome,
  problem:       SlideProblem,
  lifecycle:     SlideLifecycle,
  flow:          SlideFlow,
  agents:        SlideAgents,
  commandcenter: SlideCommandCenter,
  analytics:     SlideAnalytics,
  nlquery:       SlideNLQuery,
  workqueue:     SlideWorkQueue,
  quickstart:    SlideQuickStart,
};

/* ─────────────────────────────────────────────────────────── */
/*  Main component                                             */
/* ─────────────────────────────────────────────────────────── */
export default function UserManual({
  open,
  onClose,
}: {
  open: boolean;
  onClose: () => void;
}) {
  const [slide, setSlide] = React.useState(0);
  const [barKey, setBarKey] = React.useState(0); // incrementing re-mounts the progress bar

  const goTo = useCallback((idx: number) => {
    setSlide(idx);
    setBarKey((k) => k + 1);
  }, []);

  const prev = useCallback(() => goTo((slide - 1 + TOTAL) % TOTAL), [slide, goTo]);
  const next = useCallback(() => goTo((slide + 1) % TOTAL), [slide, goTo]);

  /* Auto-advance */
  useEffect(() => {
    if (!open) return;
    const t = setTimeout(next, AUTO_MS);
    return () => clearTimeout(t);
  }, [open, slide, next]);

  /* Keyboard nav */
  useEffect(() => {
    if (!open) return;
    const handler = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
      if (e.key === "ArrowRight") next();
      if (e.key === "ArrowLeft") prev();
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [open, onClose, next, prev]);

  /* Reset to first slide on open */
  useEffect(() => {
    if (open) { setSlide(0); setBarKey((k) => k + 1); }
  }, [open]);

  if (!open) return null;

  const current = SLIDES[slide];
  const SlideContent = SLIDE_RENDERERS[current.content];

  return (
    /* Backdrop */
    <div
      className="fixed inset-0 z-[9999] flex items-center justify-center bg-black/70 backdrop-blur-sm animate-fade-up px-4"
      onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}
    >
      {/* Modal card */}
      <div className="relative w-full max-w-2xl rounded-2xl border border-border/50 bg-background shadow-2xl overflow-hidden flex flex-col max-h-[90vh]">

        {/* Auto-advance progress bar */}
        <div className="h-0.5 w-full bg-muted/30 overflow-hidden">
          <div
            key={barKey}
            className="h-full bg-teal-400 rounded-full"
            style={{
              animation: `manual-progress ${AUTO_MS}ms linear forwards`,
            }}
          />
        </div>

        {/* Header */}
        <div className="flex items-center justify-between gap-3 px-5 py-4 border-b border-border/40 bg-card/40 shrink-0">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-teal-500/20 to-violet-500/15 border border-teal-500/30">
              <Bot className="h-4.5 w-4.5 text-teal-400" />
            </div>
            <div>
              <h2 className="text-[13px] font-bold tracking-tight">TelCortex AI — User Guide</h2>
              <p className="text-[9px] text-muted-foreground">Slide {slide + 1} of {TOTAL}</p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="rounded-lg p-1.5 text-muted-foreground hover:text-foreground hover:bg-muted/40 transition-colors"
            title="Close (Esc)"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Slide body */}
        <div className="flex-1 overflow-y-auto px-6 py-5">
          {/* Slide title */}
          <div className="mb-5">
            <h3 className="text-xl font-bold tracking-tight text-foreground">{current.title}</h3>
            <p className="text-[12px] text-muted-foreground mt-0.5">{current.subtitle}</p>
          </div>

          {/* Content */}
          <div key={slide} className="animate-fade-up">
            <SlideContent />
          </div>
        </div>

        {/* Footer: prev / dots / next */}
        <div className="flex items-center justify-between gap-4 px-5 py-4 border-t border-border/30 bg-card/30 shrink-0">
          <button
            onClick={prev}
            className="flex items-center gap-1.5 rounded-lg border border-border/35 bg-card/20 px-3 py-1.5 text-[11px] font-semibold text-muted-foreground hover:text-foreground hover:bg-card/40 transition-colors"
          >
            <ChevronLeft className="h-3.5 w-3.5" />
            Prev
          </button>

          {/* Dots */}
          <div className="flex items-center gap-1.5">
            {SLIDES.map((_, i) => (
              <button
                key={i}
                onClick={() => goTo(i)}
                title={`Go to slide ${i + 1}`}
                className={`rounded-full transition-all duration-300 ${
                  i === slide
                    ? "h-2 w-6 bg-teal-400"
                    : "h-2 w-2 bg-muted-foreground/30 hover:bg-muted-foreground/60"
                }`}
              />
            ))}
          </div>

          <button
            onClick={next}
            className="flex items-center gap-1.5 rounded-lg border border-teal-500/30 bg-teal-500/10 px-3 py-1.5 text-[11px] font-semibold text-teal-400 hover:bg-teal-500/15 transition-colors"
          >
            {slide === TOTAL - 1 ? "Restart" : "Next"}
            <ChevronRight className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {/* CSS keyframe for progress bar */}
      <style>{`
        @keyframes manual-progress {
          from { width: 0%; }
          to   { width: 100%; }
        }
      `}</style>
    </div>
  );
}
