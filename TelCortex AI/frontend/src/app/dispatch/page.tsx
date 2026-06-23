"use client";

import { useEffect, useState, useCallback } from "react";
import Link from "next/link";
import {
  Truck, Clock, MapPin, User, CheckCircle2, XCircle,
  Navigation, Wrench, Loader2, RefreshCw, AlertTriangle,
  Link2, Radio, Filter, Mail, MailCheck, Send, X,
  ShieldAlert, ListChecks, ChevronRight,
} from "lucide-react";
import { apiFetch } from "@/lib/utils";
import { useDashboardContext } from "@/contexts/DashboardContext";

// ------------------------------------------------------------------ types -- //

interface Dispatch {
  id: number;
  action_id: number | null;
  technician_name: string;
  technician_id: string;
  tower_id: string | null;
  dispatch_type: string;
  status: string;
  priority: string;
  estimated_arrival: string | null;
  actual_arrival: string | null;
  completion_notes: string | null;
  technician_email: string | null;
  email_sent_at: string | null;
  created_at: string;
  completed_at: string | null;
}

interface Summary {
  total: number;
  active: number;
  by_status: Record<string, number>;
  by_type: Record<string, number>;
  avg_resolution_minutes: number;
  technicians_busy: number;
  technicians_total: number;
}

// ---------------------------------------------------------- static config -- //

const STATUS_CONFIG: Record<string, { color: string; icon: typeof Truck; label: string }> = {
  dispatched: { color: "text-blue-400 bg-blue-500/10 border-blue-500/30",    icon: Truck,        label: "Dispatched" },
  en_route:   { color: "text-amber-400 bg-amber-500/10 border-amber-500/30", icon: Navigation,   label: "En Route"   },
  on_site:    { color: "text-teal-400 bg-teal-500/10 border-teal-500/30",    icon: Wrench,       label: "On Site"    },
  completed:  { color: "text-emerald-400 bg-emerald-500/10 border-emerald-500/30", icon: CheckCircle2, label: "Completed" },
  cancelled:  { color: "text-red-400 bg-red-500/10 border-red-500/30",       icon: XCircle,      label: "Cancelled"  },
};

const PRIORITY_COLORS: Record<string, string> = {
  P1: "text-red-400 bg-red-500/10 border-red-500/30",
  P2: "text-orange-400 bg-orange-500/10 border-orange-500/30",
  P3: "text-yellow-400 bg-yellow-500/10 border-yellow-500/30",
  P4: "text-green-400 bg-green-500/10 border-green-500/30",
};

const PRIORITY_BADGE: Record<string, string> = {
  P1: "bg-red-500",
  P2: "bg-orange-500",
  P3: "bg-yellow-500",
  P4: "bg-green-500",
};

// Mirrors TECHNICIAN_POOL from dispatch_service.py
const TECH_EMAILS: Record<string, string> = {
  "TECH-001": "carlos.rivera@telconnect.in",
  "TECH-002": "priya.sharma@telconnect.in",
  "TECH-003": "james.mitchell@telconnect.in",
  "TECH-004": "sarah.chen@telconnect.in",
  "TECH-005": "ahmed.hassan@telconnect.in",
  "TECH-006": "maria.santos@telconnect.in",
  "TECH-007": "david.kim@telconnect.in",
  "TECH-008": "elena.volkov@telconnect.in",
};

const RESOLUTION_STEPS: Record<string, string[]> = {
  maintenance: [
    "Inspect all physical connections and antenna mounts",
    "Run diagnostics on base station hardware",
    "Check and clean cooling systems / filters",
    "Verify power supply and backup batteries",
    "Update firmware if version is outdated",
    "Log all findings in the field service report",
  ],
  emergency_repair: [
    "Assess the fault immediately on arrival",
    "Isolate faulty components to prevent wider outage",
    "Restore primary traffic path or activate redundant link",
    "Notify NOC team as soon as the link is restored",
    "Replace or temporarily bypass the faulty unit",
    "Run signal quality test and confirm stable KPIs before leaving",
  ],
  inspection: [
    "Perform visual inspection of tower and equipment",
    "Check signal strength and coverage metrics",
    "Verify all alarms are cleared in the NMS",
    "Document and photograph any physical damage",
    "Submit inspection report within 2 hours of completion",
  ],
};

// ----------------------------------------------------- confirmation modal -- //

function NotifyConfirmModal({
  dispatch,
  onConfirm,
  onCancel,
  sending,
}: {
  dispatch: Dispatch;
  onConfirm: (email: string) => void;
  onCancel: () => void;
  sending: boolean;
}) {
  const resolvedEmail =
    dispatch.technician_email || TECH_EMAILS[dispatch.technician_id] || "";
  const [emailOverride, setEmailOverride] = useState(resolvedEmail);

  const typeLabel = dispatch.dispatch_type.replace(/_/g, " ");
  const steps = RESOLUTION_STEPS[dispatch.dispatch_type] ?? RESOLUTION_STEPS.inspection;
  const priority = dispatch.priority || "P3";
  const pColor = PRIORITY_BADGE[priority] ?? "bg-yellow-500";

  const formatTime = (iso: string | null) => {
    if (!iso) return "ASAP";
    return new Date(iso).toLocaleString(undefined, {
      month: "short", day: "numeric", hour: "2-digit", minute: "2-digit",
    });
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/60 backdrop-blur-sm">
      <div className="relative w-full max-w-2xl max-h-[90vh] overflow-y-auto rounded-2xl border border-white/10 bg-[#0f172a] shadow-2xl">

        {/* ---- Modal header ---- */}
        <div className="sticky top-0 z-10 flex items-center justify-between px-6 py-4
                        bg-gradient-to-r from-blue-900/60 to-teal-900/40
                        border-b border-white/10 rounded-t-2xl backdrop-blur-md">
          <div className="flex items-center gap-3">
            <div className="p-2 rounded-xl bg-blue-500/15 border border-blue-500/25">
              <Mail className="h-5 w-5 text-blue-400" />
            </div>
            <div>
              <p className="text-sm font-semibold text-white">Review Before Sending</p>
              <p className="text-[11px] text-slate-400">
                Dispatch #{dispatch.id} &mdash; briefing email to technician
              </p>
            </div>
          </div>
          <button
            onClick={onCancel}
            className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-white/10 transition-colors"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="px-6 py-5 space-y-5">

          {/* ---- Recipient row ---- */}
          <div className="flex items-start gap-4 p-4 rounded-xl bg-white/5 border border-white/10">
            <div className="p-2 rounded-lg bg-teal-500/10 border border-teal-500/20 mt-0.5 shrink-0">
              <User className="h-4 w-4 text-teal-400" />
            </div>
            <div className="flex-1 space-y-2">
              <div>
                <p className="text-xs text-slate-400 font-medium uppercase tracking-wide">Recipient</p>
                <p className="text-sm font-semibold text-white mt-0.5">
                  {dispatch.technician_name}
                  <span className="ml-2 text-[11px] font-normal text-slate-400">({dispatch.technician_id})</span>
                </p>
              </div>
              <div>
                <label className="text-[10px] text-slate-500 uppercase tracking-wide block mb-1">
                  Email address (editable)
                </label>
                <input
                  type="email"
                  value={emailOverride}
                  onChange={(e) => setEmailOverride(e.target.value)}
                  className="w-full text-sm bg-white/5 border border-white/15 rounded-lg px-3 py-2
                             text-slate-200 placeholder-slate-500 focus:outline-none
                             focus:border-blue-500/50 focus:ring-1 focus:ring-blue-500/30 transition"
                  placeholder="technician@telconnect.in"
                />
              </div>
            </div>
          </div>

          {/* ---- Dispatch details ---- */}
          <div className="rounded-xl border border-white/10 overflow-hidden">
            <div className="px-4 py-2.5 bg-white/5 border-b border-white/10 flex items-center gap-2">
              <Truck className="h-3.5 w-3.5 text-slate-400" />
              <p className="text-[11px] font-semibold text-slate-300 uppercase tracking-wide">
                Dispatch Details
              </p>
            </div>
            <div className="divide-y divide-white/5">
              {[
                ["Type",        <span className="capitalize">{typeLabel}</span>],
                ["Priority",    <span className={`text-[10px] font-bold text-white px-2 py-0.5 rounded-full ${pColor}`}>{priority}</span>],
                ["Tower / Site", dispatch.tower_id ?? "See alert details"],
                ["Dispatched",  formatTime(dispatch.created_at)],
                ["ETA on-site", formatTime(dispatch.estimated_arrival)],
              ].map(([label, val]) => (
                <div key={String(label)} className="flex items-center px-4 py-2.5 text-sm">
                  <span className="w-32 text-slate-500 text-xs shrink-0">{label}</span>
                  <span className="text-slate-200 text-xs">{val as React.ReactNode}</span>
                </div>
              ))}
            </div>
          </div>

          {/* ---- Resolution checklist preview ---- */}
          <div className="rounded-xl border border-white/10 overflow-hidden">
            <div className="px-4 py-2.5 bg-white/5 border-b border-white/10 flex items-center gap-2">
              <ListChecks className="h-3.5 w-3.5 text-emerald-400" />
              <p className="text-[11px] font-semibold text-slate-300 uppercase tracking-wide">
                Resolution Checklist (will be included in email)
              </p>
            </div>
            <div className="px-4 py-3 space-y-2">
              {steps.map((step, i) => (
                <div key={i} className="flex items-start gap-2.5">
                  <span className="shrink-0 mt-0.5 w-5 h-5 rounded-full bg-blue-500/15 border border-blue-500/25
                                   text-blue-400 text-[10px] font-bold flex items-center justify-center">
                    {i + 1}
                  </span>
                  <p className="text-[12px] text-slate-300 leading-relaxed">{step}</p>
                </div>
              ))}
            </div>
          </div>

          {/* ---- From / subject preview ---- */}
          <div className="p-3 rounded-xl bg-blue-500/5 border border-blue-500/15 text-[11px] text-slate-400 space-y-1">
            <p><span className="text-slate-500">From:</span> <span className="text-slate-300">noc@telCortex.in</span></p>
            <p>
              <span className="text-slate-500">Subject:</span>{" "}
              <span className="text-slate-300">
                [{priority}] Dispatch #{dispatch.id} &mdash; {typeLabel} at {dispatch.tower_id || "Site"}
              </span>
            </p>
          </div>

          {/* ---- Warning if email is blank ---- */}
          {!emailOverride.trim() && (
            <div className="flex items-center gap-2 p-3 rounded-xl bg-amber-500/10 border border-amber-500/20 text-amber-400 text-xs">
              <ShieldAlert className="h-4 w-4 shrink-0" />
              Please enter a valid email address before sending.
            </div>
          )}
        </div>

        {/* ---- Footer actions ---- */}
        <div className="sticky bottom-0 flex items-center justify-end gap-3 px-6 py-4
                        bg-[#0f172a]/90 border-t border-white/10 rounded-b-2xl backdrop-blur-md">
          <button
            onClick={onCancel}
            disabled={sending}
            className="px-4 py-2 text-sm rounded-xl border border-white/15
                       text-slate-300 hover:bg-white/5 transition-colors disabled:opacity-50"
          >
            Cancel
          </button>
          <button
            onClick={() => onConfirm(emailOverride.trim())}
            disabled={sending || !emailOverride.trim()}
            className="flex items-center gap-2 px-5 py-2 text-sm font-semibold rounded-xl
                       bg-blue-600 hover:bg-blue-500 text-white transition-colors
                       disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {sending
              ? <Loader2 className="h-4 w-4 animate-spin" />
              : <Send className="h-4 w-4" />}
            Confirm &amp; Send
          </button>
        </div>
      </div>
    </div>
  );
}

// --------------------------------------------------------- main page -- //

export default function DispatchPage() {
  const { refreshKey } = useDashboardContext();
  const [dispatches, setDispatches] = useState<Dispatch[]>([]);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState<string>("");
  const [incidentsOnly, setIncidentsOnly] = useState(false);
  const [updating, setUpdating] = useState<number | null>(null);
  const [sending, setSending] = useState(false);
  const [confirmDispatch, setConfirmDispatch] = useState<Dispatch | null>(null);
  const [toast, setToast] = useState<{ msg: string; ok: boolean } | null>(null);

  const showToast = (msg: string, ok = true) => {
    setToast({ msg, ok });
    setTimeout(() => setToast(null), 4000);
  };

  const fetchData = useCallback(async () => {
    try {
      const [dispRes, sumRes] = await Promise.all([
        apiFetch<{ items: Dispatch[] }>(`/api/dispatch/${filter ? `?status=${filter}` : ""}`),
        apiFetch<Summary>("/api/dispatch/summary"),
      ]);
      setDispatches(dispRes.data.items || []);
      setSummary(sumRes.data);
    } catch { /* ignore */ } finally {
      setLoading(false);
    }
  }, [filter]);

  useEffect(() => { fetchData(); }, [fetchData, refreshKey]);

  const updateStatus = async (id: number, status: string) => {
    setUpdating(id);
    try {
      await apiFetch(`/api/dispatch/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ status }),
      });
      await fetchData();
    } catch { /* ignore */ } finally {
      setUpdating(null);
    }
  };

  // Opens the confirmation modal
  const openNotifyModal = (d: Dispatch) => setConfirmDispatch(d);

  // Called after the user clicks "Confirm & Send" in the modal
  const confirmAndSend = async (email: string) => {
    if (!confirmDispatch) return;
    setSending(true);
    try {
      const res = await apiFetch<{ smtp_queued: boolean; email: string }>(
        `/api/dispatch/${confirmDispatch.id}/notify`,
        { method: "POST", body: JSON.stringify({ technician_email: email }) },
      );
      setConfirmDispatch(null);
      if (res.data.smtp_queued) {
        showToast(`Briefing email sent to ${res.data.email}`);
      } else {
        showToast("Notification recorded (configure SMTP in .env for real delivery)", true);
      }
      await fetchData();
    } catch {
      showToast("Failed to send notification", false);
    } finally {
      setSending(false);
    }
  };

  const formatTime = (iso: string | null) => {
    if (!iso) return "—";
    return new Date(iso).toLocaleString(undefined, {
      month: "short", day: "numeric", hour: "2-digit", minute: "2-digit",
    });
  };

  const fromIncidentsCount = dispatches.filter((d) => d.action_id !== null).length;
  const visibleDispatches = incidentsOnly
    ? dispatches.filter((d) => d.action_id !== null)
    : dispatches;

  return (
    <div className="max-w-[1600px] mx-auto space-y-5">

      {/* Confirmation modal */}
      {confirmDispatch && (
        <NotifyConfirmModal
          dispatch={confirmDispatch}
          onConfirm={confirmAndSend}
          onCancel={() => setConfirmDispatch(null)}
          sending={sending}
        />
      )}

      {/* Toast */}
      {toast && (
        <div className={`fixed top-5 right-5 z-50 flex items-center gap-2 px-4 py-3 rounded-xl border text-sm font-medium shadow-xl transition-all ${
          toast.ok
            ? "bg-emerald-500/15 text-emerald-400 border-emerald-500/30"
            : "bg-red-500/15 text-red-400 border-red-500/30"
        }`}>
          {toast.ok ? <MailCheck className="h-4 w-4" /> : <XCircle className="h-4 w-4" />}
          {toast.msg}
        </div>
      )}

      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-semibold text-foreground flex items-center gap-2">
            <Truck className="h-5 w-5 text-teal-400" />
            Technician Tracker
          </h2>
          <p className="text-xs text-muted-foreground">
            Track field dispatches linked to resolved alerts and tickets
          </p>
        </div>
        <button
          onClick={fetchData}
          className="flex items-center gap-1.5 text-[11px] px-3 py-1.5 rounded-lg border border-border/30 text-muted-foreground hover:text-foreground hover:bg-muted/40 transition-colors"
        >
          <RefreshCw className="h-3 w-3" />
          Refresh
        </button>
      </div>

      {/* Summary cards */}
      {summary && (
        <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
          <SummaryCard label="Active Dispatches"  value={summary.active}                                      accent="from-blue-500/20 to-blue-500/5"   color="text-blue-400"   />
          <SummaryCard label="Total Dispatches"   value={summary.total}                                       accent="from-teal-500/20 to-teal-500/5"   color="text-teal-400"   />
          <SummaryCard label="Avg Resolution"     value={`${summary.avg_resolution_minutes}m`}                accent="from-violet-500/20 to-violet-500/5" color="text-violet-400" />
          <SummaryCard label="Technicians Busy"   value={`${summary.technicians_busy}/${summary.technicians_total}`} accent="from-amber-500/20 to-amber-500/5" color="text-amber-400" />
          <SummaryCard label="From Incidents"     value={fromIncidentsCount}                                  accent="from-red-500/20 to-red-500/5"     color="text-red-400"    />
        </div>
      )}

      {/* Info banner */}
      <div className="flex items-start gap-3 rounded-xl border border-teal-500/20 bg-teal-500/5 px-4 py-3">
        <Link2 className="h-4 w-4 text-teal-400 mt-0.5 shrink-0" />
        <div className="space-y-0.5">
          <p className="text-[12px] font-semibold text-teal-300">
            Dispatches are auto-created when a &quot;Dispatch Field Tech&quot; action is executed on an alert or ticket.
          </p>
          <p className="text-[11px] text-muted-foreground">
            Cards marked with <span className="text-amber-400 font-medium">Via Action</span> were triggered from an incident.
            Use the <span className="font-medium text-foreground">Incidents Only</span> filter to focus on those.
          </p>
        </div>
      </div>

      {/* Filters */}
      <div className="flex items-center gap-2 flex-wrap">
        {["", "dispatched", "en_route", "on_site", "completed", "cancelled"].map((s) => (
          <button
            key={s}
            onClick={() => setFilter(s)}
            className={`text-[11px] px-3 py-1.5 rounded-lg border transition-colors ${
              filter === s
                ? "border-teal-500/30 bg-teal-500/10 text-teal-400"
                : "border-border/30 text-muted-foreground hover:text-foreground hover:bg-muted/40"
            }`}
          >
            {s ? STATUS_CONFIG[s]?.label || s : "All"}
          </button>
        ))}

        <div className="h-4 w-px bg-border/40" />

        <button
          onClick={() => setIncidentsOnly((v) => !v)}
          className={`flex items-center gap-1.5 text-[11px] px-3 py-1.5 rounded-lg border transition-colors ${
            incidentsOnly
              ? "border-amber-500/40 bg-amber-500/10 text-amber-400"
              : "border-border/30 text-muted-foreground hover:text-foreground hover:bg-muted/40"
          }`}
        >
          <Filter className="h-3 w-3" />
          Incidents Only
          {fromIncidentsCount > 0 && (
            <span className={`text-[9px] font-bold px-1.5 py-0.5 rounded-full ${
              incidentsOnly ? "bg-amber-500/20 text-amber-300" : "bg-muted text-muted-foreground"
            }`}>
              {fromIncidentsCount}
            </span>
          )}
        </button>
      </div>

      {/* Dispatch list */}
      {loading ? (
        <div className="flex items-center justify-center py-16">
          <Loader2 className="h-6 w-6 text-teal-400 animate-spin" />
        </div>
      ) : visibleDispatches.length === 0 ? (
        <div className="text-center py-16 text-muted-foreground">
          <Truck className="h-10 w-10 mx-auto mb-3 opacity-30" />
          <p className="text-sm">
            {incidentsOnly ? "No incident-linked dispatches found" : "No dispatches found"}
          </p>
          <p className="text-xs mt-1">
            {incidentsOnly
              ? "Dispatches are linked to incidents when a 'Dispatch Field Tech' action is triggered from an alert or ticket"
              : "Dispatches are auto-created when maintenance or reroute actions are executed"}
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
          {visibleDispatches.map((d) => {
            const cfg = STATUS_CONFIG[d.status] || STATUS_CONFIG.dispatched;
            const Icon = cfg.icon;
            const isIncidentLinked = d.action_id !== null;

            return (
              <div
                key={d.id}
                className={`glass rounded-xl p-4 space-y-3 border transition-colors ${
                  isIncidentLinked
                    ? "border-amber-500/25 hover:border-amber-500/40"
                    : "border-border/30 hover:border-border/50"
                }`}
              >
                {/* Card header */}
                <div className="flex items-start justify-between">
                  <div className="flex items-center gap-2">
                    <div className={`p-1.5 rounded-lg border ${cfg.color}`}>
                      <Icon className="h-4 w-4" />
                    </div>
                    <div>
                      <p className="text-[13px] font-medium text-foreground capitalize">
                        {d.dispatch_type.replace(/_/g, " ")}
                      </p>
                      <p className="text-[10px] text-muted-foreground">Dispatch #{d.id}</p>
                    </div>
                  </div>
                  <span className={`text-[10px] font-semibold px-2 py-0.5 rounded-full border ${PRIORITY_COLORS[d.priority] || ""}`}>
                    {d.priority}
                  </span>
                </div>

                {/* Incident linkage badge */}
                {isIncidentLinked ? (
                  <Link
                    href="/alerts"
                    className="flex items-center gap-1.5 text-[10px] font-semibold text-amber-400 bg-amber-500/10 border border-amber-500/20 rounded-lg px-2.5 py-1.5 hover:bg-amber-500/20 transition-colors w-fit"
                  >
                    <AlertTriangle className="h-3 w-3" />
                    Via Action #{d.action_id} &middot; View Alert
                  </Link>
                ) : (
                  <span className="flex items-center gap-1.5 text-[10px] text-muted-foreground bg-muted/30 border border-border/20 rounded-lg px-2.5 py-1.5 w-fit">
                    <Radio className="h-3 w-3" />
                    Direct Dispatch
                  </span>
                )}

                {/* Details */}
                <div className="space-y-1.5">
                  <div className="flex items-center gap-2 text-[12px]">
                    <User className="h-3 w-3 text-muted-foreground" />
                    <span className="text-foreground">{d.technician_name}</span>
                    <span className="text-muted-foreground">({d.technician_id})</span>
                  </div>
                  {d.tower_id && (
                    <div className="flex items-center gap-2 text-[12px]">
                      <MapPin className="h-3 w-3 text-muted-foreground" />
                      <span className="text-foreground">Tower {d.tower_id}</span>
                    </div>
                  )}
                  <div className="flex items-center gap-2 text-[12px]">
                    <Clock className="h-3 w-3 text-muted-foreground" />
                    <span className="text-muted-foreground">Created: {formatTime(d.created_at)}</span>
                  </div>
                  {d.estimated_arrival && (
                    <div className="flex items-center gap-2 text-[12px]">
                      <Navigation className="h-3 w-3 text-muted-foreground" />
                      <span className="text-muted-foreground">ETA: {formatTime(d.estimated_arrival)}</span>
                    </div>
                  )}
                  {d.completion_notes && (
                    <p className="text-[11px] text-muted-foreground mt-1 italic">{d.completion_notes}</p>
                  )}
                  {d.email_sent_at && (
                    <div className="flex items-center gap-1.5 text-[10px] text-emerald-400">
                      <MailCheck className="h-3 w-3" />
                      <span>Briefing sent {formatTime(d.email_sent_at)}</span>
                    </div>
                  )}
                </div>

                {/* Status + actions */}
                <div className="flex items-center justify-between flex-wrap gap-2">
                  <span className={`text-[10px] font-semibold px-2.5 py-1 rounded-full border ${cfg.color}`}>
                    {cfg.label}
                  </span>

                  <div className="flex items-center gap-1.5 flex-wrap">
                    {/* Notify button — opens confirmation modal */}
                    <button
                      onClick={() => openNotifyModal(d)}
                      title={d.email_sent_at ? "Resend briefing email" : "Send briefing email to technician"}
                      className={`flex items-center gap-1 text-[10px] px-2 py-1 rounded-md border transition-colors ${
                        d.email_sent_at
                          ? "bg-emerald-500/10 text-emerald-400 border-emerald-500/20 hover:bg-emerald-500/20"
                          : "bg-blue-500/10 text-blue-400 border-blue-500/20 hover:bg-blue-500/20"
                      }`}
                    >
                      {d.email_sent_at
                        ? <MailCheck className="h-3 w-3" />
                        : <Mail className="h-3 w-3" />}
                      {d.email_sent_at ? "Resend" : "Notify"}
                      <ChevronRight className="h-2.5 w-2.5 opacity-50" />
                    </button>

                    {!["completed", "cancelled"].includes(d.status) && (
                      <>
                        {d.status === "dispatched" && (
                          <button
                            onClick={() => updateStatus(d.id, "en_route")}
                            disabled={updating === d.id}
                            className="text-[10px] px-2 py-1 rounded-md bg-amber-500/10 text-amber-400 border border-amber-500/20 hover:bg-amber-500/20 transition-colors"
                          >
                            {updating === d.id ? <Loader2 className="h-3 w-3 animate-spin" /> : "En Route"}
                          </button>
                        )}
                        {d.status === "en_route" && (
                          <button
                            onClick={() => updateStatus(d.id, "on_site")}
                            disabled={updating === d.id}
                            className="text-[10px] px-2 py-1 rounded-md bg-teal-500/10 text-teal-400 border border-teal-500/20 hover:bg-teal-500/20 transition-colors"
                          >
                            {updating === d.id ? <Loader2 className="h-3 w-3 animate-spin" /> : "Arrived"}
                          </button>
                        )}
                        {d.status === "on_site" && (
                          <button
                            onClick={() => updateStatus(d.id, "completed")}
                            disabled={updating === d.id}
                            className="text-[10px] px-2 py-1 rounded-md bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 hover:bg-emerald-500/20 transition-colors"
                          >
                            {updating === d.id ? <Loader2 className="h-3 w-3 animate-spin" /> : "Complete"}
                          </button>
                        )}
                        <button
                          onClick={() => updateStatus(d.id, "cancelled")}
                          disabled={updating === d.id}
                          className="text-[10px] px-2 py-1 rounded-md bg-red-500/10 text-red-400 border border-red-500/20 hover:bg-red-500/20 transition-colors"
                        >
                          Cancel
                        </button>
                      </>
                    )}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

function SummaryCard({
  label, value, accent, color,
}: {
  label: string; value: string | number; accent: string; color: string;
}) {
  return (
    <div className={`glass rounded-xl p-4 bg-gradient-to-br ${accent}`}>
      <p className="text-[11px] text-muted-foreground font-medium">{label}</p>
      <p className={`text-2xl font-bold mt-1 ${color}`}>{value}</p>
    </div>
  );
}
