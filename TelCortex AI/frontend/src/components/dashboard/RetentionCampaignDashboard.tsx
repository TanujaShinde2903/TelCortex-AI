"use client";

import { useState, useCallback, useEffect } from "react";
import {
  Mail, CheckCircle2, XCircle, Send, RefreshCw, Loader2,
  ChevronLeft, ChevronRight, Eye, Edit3, MessageSquare,
  Sparkles, Users, Clock, BarChart3, ThumbsUp, AlertCircle,
  Zap, X,
} from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useApi } from "@/hooks/useApi";
import { useOperatorContext } from "@/contexts/OperatorContext";
import {
  STATUS_STYLES, STATUS_LABELS, FEEDBACK_STYLES, FEEDBACK_LABELS, RISK_TIER_STYLE,
} from "@/lib/retention-campaign-types";
import type {
  RetentionCampaign, CampaignStats, CampaignListResponse,
  CampaignStatus, CampaignFeedback,
} from "@/lib/retention-campaign-types";

// --------------------------------------------------------------------------- //
// Stats bar                                                                    //
// --------------------------------------------------------------------------- //

function StatsBar({ stats, loading }: { stats?: CampaignStats; loading: boolean }) {
  const cards = [
    { label: "Total Campaigns", value: stats?.total ?? 0, icon: Mail, color: "text-teal-400" },
    { label: "Pending Review",  value: stats?.pending ?? 0, icon: Clock, color: "text-amber-400" },
    { label: "Approved",        value: stats?.approved ?? 0, icon: CheckCircle2, color: "text-emerald-400" },
    { label: "Sent",            value: stats?.sent ?? 0, icon: Send, color: "text-blue-400" },
  ];
  return (
    <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
      {cards.map(({ label, value, icon: Icon, color }) => (
        <div key={label} className="glass rounded-xl p-4 border border-white/10 flex flex-col gap-2">
          <div className="flex items-center justify-between">
            <span className="text-xs text-muted-foreground font-medium">{label}</span>
            <div className={`p-1.5 rounded-lg bg-white/5 ${color}`}>
              <Icon className="h-3.5 w-3.5" />
            </div>
          </div>
          {loading ? (
            <Skeleton className="h-7 w-16" />
          ) : (
            <span className={`text-2xl font-bold tabular-nums ${color}`}>{value}</span>
          )}
        </div>
      ))}
    </div>
  );
}

// --------------------------------------------------------------------------- //
// Email preview modal                                                           //
// --------------------------------------------------------------------------- //

interface EmailPreviewProps {
  campaign: RetentionCampaign;
  onClose: () => void;
  onApprove: () => void;
  onReject: () => void;
  onSend: (email: string) => void;
  onEdit: (subject: string, body: string) => void;
  onFeedback: (fb: CampaignFeedback) => void;
  actionLoading: boolean;
}

function EmailPreviewModal({
  campaign, onClose, onApprove, onReject, onSend, onEdit, onFeedback, actionLoading,
}: EmailPreviewProps) {
  const [tab, setTab] = useState<"preview" | "edit" | "feedback">("preview");
  const [editSubject, setEditSubject] = useState(campaign.email_subject ?? "");
  const [editBody, setEditBody] = useState(campaign.email_body ?? "");
  const [recipientEmail, setRecipientEmail] = useState(campaign.subscriber_email ?? "");
  const [managerNotes, setManagerNotes] = useState(campaign.manager_notes ?? "");

  const isEditing = tab === "edit";
  const isFeedback = tab === "feedback";

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/60 backdrop-blur-sm">
      <div className="w-full max-w-3xl max-h-[90vh] flex flex-col glass rounded-2xl border border-white/15 shadow-2xl overflow-hidden">
        {/* Header */}
        <div className="flex items-center justify-between px-5 py-4 border-b border-white/10 bg-white/[0.03]">
          <div className="flex items-center gap-3">
            <Mail className="h-4 w-4 text-teal-400" />
            <div>
              <p className="text-sm font-semibold text-foreground truncate max-w-md">
                {campaign.email_subject}
              </p>
              <p className="text-xs text-muted-foreground">
                {campaign.subscriber_id} - <span className="capitalize">{campaign.risk_tier}</span> risk -{" "}
                <span className={`inline-flex items-center px-1.5 py-0.5 rounded border text-[10px] font-semibold ${
                  STATUS_STYLES[campaign.status]
                }`}>{STATUS_LABELS[campaign.status]}</span>
              </p>
            </div>
          </div>
          <button onClick={onClose} className="p-1.5 rounded-lg text-muted-foreground hover:text-foreground hover:bg-white/10 transition-colors">
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Strategy pill */}
        <div className="px-5 py-3 border-b border-white/8 flex items-center gap-3 flex-wrap">
          <span className="text-lg">{campaign.offer_details?.icon ?? "??"}</span>
          <div className="flex-1 min-w-0">
            <p className="text-xs font-semibold text-foreground">{campaign.strategy_title}</p>
            <p className="text-[11px] text-muted-foreground truncate">{campaign.strategy_detail}</p>
          </div>
          <div className="flex gap-1.5">
            {(["preview", "edit", "feedback"] as const).map(t => (
              <button
                key={t}
                onClick={() => setTab(t)}
                className={`px-3 py-1 rounded-lg text-xs font-medium transition-colors ${
                  tab === t
                    ? "bg-teal-500/20 text-teal-400 border border-teal-500/30"
                    : "text-muted-foreground hover:text-foreground hover:bg-white/5"
                }`}
              >
                {t === "preview" ? "Preview" : t === "edit" ? "Edit" : "Feedback"}
              </button>
            ))}
          </div>
        </div>

        {/* Content area */}
        <div className="flex-1 overflow-auto">
          {tab === "preview" && (
            <iframe
              srcDoc={campaign.email_body}
              title="Email Preview"
              className="w-full h-full min-h-[400px] border-0 bg-white"
              sandbox="allow-same-origin"
            />
          )}

          {tab === "edit" && (
            <div className="p-5 space-y-4">
              <div>
                <label className="block text-xs font-semibold text-muted-foreground mb-1.5">Subject Line</label>
                <input
                  type="text"
                  value={editSubject}
                  onChange={e => setEditSubject(e.target.value)}
                  className="w-full rounded-lg bg-white/5 border border-white/15 px-3 py-2 text-sm text-foreground focus:outline-none focus:border-teal-500/50"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-muted-foreground mb-1.5">Email Body (HTML)</label>
                <textarea
                  value={editBody}
                  onChange={e => setEditBody(e.target.value)}
                  rows={12}
                  className="w-full rounded-lg bg-white/5 border border-white/15 px-3 py-2 text-xs text-foreground font-mono focus:outline-none focus:border-teal-500/50 resize-none"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-muted-foreground mb-1.5">Manager Notes</label>
                <input
                  type="text"
                  value={managerNotes}
                  onChange={e => setManagerNotes(e.target.value)}
                  placeholder="Internal note..."
                  className="w-full rounded-lg bg-white/5 border border-white/15 px-3 py-2 text-sm text-foreground focus:outline-none focus:border-teal-500/50"
                />
              </div>
              <button
                onClick={() => onEdit(editSubject, editBody)}
                disabled={actionLoading}
                className="flex items-center gap-2 px-4 py-2 rounded-lg bg-teal-500/20 text-teal-400 border border-teal-500/30 text-sm font-medium hover:bg-teal-500/30 transition-colors disabled:opacity-50"
              >
                {actionLoading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Edit3 className="h-3.5 w-3.5" />}
                Save Edits
              </button>
            </div>
          )}

          {tab === "feedback" && (
            <div className="p-5 space-y-5">
              <div className="rounded-xl border border-white/10 bg-white/[0.02] p-4">
                <p className="text-xs font-semibold text-muted-foreground mb-3">Current Feedback</p>
                {campaign.feedback ? (
                  <span className={`inline-flex items-center px-2.5 py-1 rounded-full border text-xs font-semibold ${
                    FEEDBACK_STYLES[campaign.feedback]
                  }`}>{FEEDBACK_LABELS[campaign.feedback]}</span>
                ) : (
                  <p className="text-xs text-muted-foreground">No feedback recorded yet.</p>
                )}
              </div>
              <div>
                <p className="text-xs font-semibold text-muted-foreground mb-3">Record Outcome</p>
                <div className="grid grid-cols-2 gap-2">
                  {(["offer_accepted", "retained", "churned", "no_response"] as CampaignFeedback[]).map(fb => (
                    <button
                      key={fb}
                      onClick={() => onFeedback(fb)}
                      disabled={actionLoading}
                      className={`px-3 py-2.5 rounded-lg border text-xs font-semibold text-left transition-colors disabled:opacity-50 ${
                        campaign.feedback === fb
                          ? FEEDBACK_STYLES[fb]
                          : "bg-white/5 border-white/10 text-muted-foreground hover:text-foreground hover:bg-white/8"
                      }`}
                    >
                      {FEEDBACK_LABELS[fb]}
                    </button>
                  ))}
                </div>
              </div>
            </div>
          )}
        </div>

        {/* Action footer */}
        <div className="px-5 py-4 border-t border-white/10 bg-white/[0.02] flex items-center gap-3 flex-wrap">
          {campaign.status === "pending" && (
            <>
              <button
                onClick={onApprove}
                disabled={actionLoading}
                className="flex items-center gap-2 px-4 py-2 rounded-lg bg-emerald-500/20 text-emerald-400 border border-emerald-500/30 text-sm font-semibold hover:bg-emerald-500/30 transition-colors disabled:opacity-50"
              >
                {actionLoading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <CheckCircle2 className="h-3.5 w-3.5" />}
                Approve
              </button>
              <button
                onClick={onReject}
                disabled={actionLoading}
                className="flex items-center gap-2 px-4 py-2 rounded-lg bg-red-500/15 text-red-400 border border-red-500/25 text-sm font-semibold hover:bg-red-500/25 transition-colors disabled:opacity-50"
              >
                {actionLoading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <XCircle className="h-3.5 w-3.5" />}
                Reject
              </button>
            </>
          )}

          {(campaign.status === "approved" || campaign.status === "pending") && (
            <div className="flex items-center gap-2 flex-1 min-w-0">
              <input
                type="email"
                value={recipientEmail}
                onChange={e => setRecipientEmail(e.target.value)}
                placeholder="Customer email address"
                className="flex-1 min-w-0 rounded-lg bg-white/5 border border-white/15 px-3 py-2 text-sm text-foreground focus:outline-none focus:border-blue-500/50"
              />
              <button
                onClick={() => onSend(recipientEmail)}
                disabled={actionLoading}
                className="flex items-center gap-2 px-4 py-2 rounded-lg bg-blue-500/20 text-blue-400 border border-blue-500/30 text-sm font-semibold hover:bg-blue-500/30 transition-colors disabled:opacity-50 shrink-0"
              >
                {actionLoading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Send className="h-3.5 w-3.5" />}
                Send
              </button>
            </div>
          )}

          {campaign.status === "sent" && (
            <div className="flex items-center gap-2 text-xs text-blue-400">
              <Send className="h-3.5 w-3.5" />
              Sent{campaign.sent_at ? ` on ${new Date(campaign.sent_at).toLocaleDateString()}` : ""}
              {campaign.subscriber_email && ` to ${campaign.subscriber_email}`}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

// --------------------------------------------------------------------------- //
// Campaign row                                                                  //
// --------------------------------------------------------------------------- //

function CampaignRow({
  campaign,
  onSelect,
}: {
  campaign: RetentionCampaign;
  onSelect: (c: RetentionCampaign) => void;
}) {
  return (
    <div
      className="grid grid-cols-[1.4fr_0.8fr_1fr_1.4fr_1fr_0.8fr] gap-3 px-4 py-3 text-xs items-center hover:bg-white/5 transition-colors cursor-pointer border-b border-white/5 last:border-0"
      onClick={() => onSelect(campaign)}
    >
      <span className="font-mono text-foreground truncate">{campaign.subscriber_id}</span>
      <span>
        <span className={`inline-flex items-center px-2 py-0.5 rounded-md border text-[11px] font-semibold ${
          RISK_TIER_STYLE[campaign.risk_tier] ?? "bg-white/5 border-white/10 text-muted-foreground"
        }`}>
          {campaign.risk_tier}
        </span>
      </span>
      <span className="text-foreground/80 truncate">{campaign.strategy_title}</span>
      <span className="text-muted-foreground truncate">{campaign.primary_reason}</span>
      <span>
        <span className={`inline-flex items-center px-2 py-0.5 rounded-md border text-[11px] font-semibold ${STATUS_STYLES[campaign.status]}`}>
          {STATUS_LABELS[campaign.status]}
        </span>
      </span>
      <button
        onClick={e => { e.stopPropagation(); onSelect(campaign); }}
        className="flex items-center gap-1.5 text-teal-400 hover:text-teal-300 font-medium"
      >
        <Eye className="h-3.5 w-3.5" />
        Review
      </button>
    </div>
  );
}

// --------------------------------------------------------------------------- //
// Main dashboard                                                                //
// --------------------------------------------------------------------------- //

export default function RetentionCampaignDashboard() {
  const { operatorId } = useOperatorContext();

  const { data: statsData, loading: statsLoading, execute: fetchStats } =
    useApi<CampaignStats>();
  const { data: listData, loading: listLoading, execute: fetchList } =
    useApi<CampaignListResponse>();

  const [statusFilter, setStatusFilter] = useState<CampaignStatus | "">("");
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<RetentionCampaign | null>(null);
  const [actionLoading, setActionLoading] = useState(false);
  const [generateLoading, setGenerateLoading] = useState(false);
  const [toast, setToast] = useState<{ msg: string; ok: boolean } | null>(null);

  const showToast = (msg: string, ok = true) => {
    setToast({ msg, ok });
    setTimeout(() => setToast(null), 3500);
  };

  const reload = useCallback(() => {
    fetchStats(`/api/retention/stats?operator_id=${operatorId}`);
    fetchList(
      `/api/retention/campaigns?operator_id=${operatorId}&page=${page}&per_page=20${
        statusFilter ? `&status=${statusFilter}` : ""
      }`
    );
  }, [operatorId, page, statusFilter, fetchStats, fetchList]);

  useEffect(() => { reload(); }, [reload]);

  const stats = statsData;
  const list = listData;

  // ?? Actions ??????????????????????????????????????????????????????? //

  async function callApi(url: string, method: string, body?: object) {
    const res = await fetch(url, {
      method,
      headers: { "Content-Type": "application/json" },
      body: body ? JSON.stringify(body) : undefined,
    });
    return res.json();
  }

  const handleGenerateBulk = async () => {
    setGenerateLoading(true);
    try {
      const res = await callApi(
        `/api/retention/campaigns/generate-bulk?operator_id=${operatorId}`,
        "POST",
        { limit: 50 },
      );
      if (res.status === "ok") {
        showToast(`Generated campaigns for ${res.data.attempted} high-risk customers`);
        reload();
      } else {
        showToast(res.message ?? "Generation failed", false);
      }
    } finally {
      setGenerateLoading(false);
    }
  };

  const handleApprove = async () => {
    if (!selected) return;
    setActionLoading(true);
    try {
      const res = await callApi(`/api/retention/campaigns/${selected.id}/approve`, "PUT");
      if (res.status === "ok") {
        showToast("Campaign approved");
        setSelected(res.data);
        reload();
      } else showToast(res.message ?? "Failed", false);
    } finally { setActionLoading(false); }
  };

  const handleReject = async () => {
    if (!selected) return;
    setActionLoading(true);
    try {
      const res = await callApi(`/api/retention/campaigns/${selected.id}/reject`, "PUT");
      if (res.status === "ok") {
        showToast("Campaign rejected");
        setSelected(res.data);
        reload();
      } else showToast(res.message ?? "Failed", false);
    } finally { setActionLoading(false); }
  };

  const handleSend = async (recipientEmail: string) => {
    if (!selected) return;
    setActionLoading(true);
    try {
      const res = await callApi(`/api/retention/campaigns/${selected.id}/send`, "POST", {
        recipient_email: recipientEmail,
      });
      if (res.status === "ok") {
        showToast("Email sent successfully!");
        setSelected(null);
        reload();
      } else showToast(res.message ?? "Send failed", false);
    } finally { setActionLoading(false); }
  };

  const handleEdit = async (subject: string, body: string) => {
    if (!selected) return;
    setActionLoading(true);
    try {
      const res = await callApi(`/api/retention/campaigns/${selected.id}/edit`, "PUT", {
        email_subject: subject,
        email_body: body,
      });
      if (res.status === "ok") {
        showToast("Email updated");
        setSelected(res.data);
        reload();
      } else showToast(res.message ?? "Edit failed", false);
    } finally { setActionLoading(false); }
  };

  const handleFeedback = async (feedback: CampaignFeedback) => {
    if (!selected) return;
    setActionLoading(true);
    try {
      const res = await callApi(`/api/retention/campaigns/${selected.id}/feedback`, "POST", { feedback });
      if (res.status === "ok") {
        showToast("Feedback recorded - model will learn from this");
        setSelected(res.data);
        reload();
      } else showToast(res.message ?? "Feedback failed", false);
    } finally { setActionLoading(false); }
  };

  const totalPages = list?.pages ?? 1;

  return (
    <div className="space-y-5">
      {/* Toast */}
      {toast && (
        <div className={`fixed top-5 right-5 z-[60] flex items-center gap-2 px-4 py-3 rounded-xl border text-sm font-medium shadow-xl transition-all ${
          toast.ok
            ? "bg-emerald-500/15 text-emerald-400 border-emerald-500/30"
            : "bg-red-500/15 text-red-400 border-red-500/30"
        }`}>
          {toast.ok ? <CheckCircle2 className="h-4 w-4" /> : <AlertCircle className="h-4 w-4" />}
          {toast.msg}
        </div>
      )}

      {/* Header card */}
      <Card className="glass border-white/10">
        <CardHeader className="pb-3">
          <div className="flex items-center justify-between flex-wrap gap-3">
            <CardTitle className="text-sm font-semibold flex items-center gap-2">
              <Mail className="h-4 w-4 text-teal-400" />
              Email Retention Campaigns
              <span className="text-xs font-normal text-muted-foreground">- Human approval before sending</span>
            </CardTitle>
            <div className="flex items-center gap-2">
              <button
                onClick={reload}
                disabled={statsLoading || listLoading}
                className="p-1.5 rounded-lg text-muted-foreground hover:text-foreground hover:bg-white/5 transition-colors disabled:opacity-50"
                title="Refresh"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${(statsLoading || listLoading) ? "animate-spin" : ""}`} />
              </button>
              <button
                onClick={handleGenerateBulk}
                disabled={generateLoading}
                className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-teal-500/20 text-teal-400 border border-teal-500/30 text-xs font-semibold hover:bg-teal-500/30 transition-colors disabled:opacity-50"
              >
                {generateLoading
                  ? <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  : <Sparkles className="h-3.5 w-3.5" />}
                Generate Campaigns
              </button>
            </div>
          </div>
        </CardHeader>
        <CardContent className="space-y-5">
          {/* Pipeline flow banner */}
          <div className="flex items-center gap-1 flex-wrap text-xs text-muted-foreground">
            {[
              { icon: Sparkles, label: "AI Email Generation", color: "text-violet-400" },
              { icon: Eye, label: "Approval Dashboard", color: "text-amber-400" },
              { icon: CheckCircle2, label: "Approve / Edit / Reject", color: "text-emerald-400" },
              { icon: Send, label: "Send Email", color: "text-blue-400" },
              { icon: BarChart3, label: "Feedback Loop", color: "text-rose-400" },
            ].map(({ icon: Icon, label, color }, i, arr) => (
              <span key={label} className="flex items-center gap-1">
                <span className={`flex items-center gap-1 ${color} font-medium`}>
                  <Icon className="h-3 w-3" />
                  {label}
                </span>
                {i < arr.length - 1 && <ChevronRight className="h-3.5 w-3.5 text-muted-foreground/40" />}
              </span>
            ))}
          </div>

          {/* Stats */}
          <StatsBar stats={stats} loading={statsLoading} />

          {/* Feedback summary */}
          {stats && Object.keys(stats.feedback ?? {}).length > 0 && (
            <div className="flex items-center gap-3 flex-wrap">
              <span className="text-xs text-muted-foreground font-medium flex items-center gap-1.5">
                <ThumbsUp className="h-3.5 w-3.5" /> Feedback Loop:
              </span>
              {(Object.entries(stats.feedback) as [CampaignFeedback, number][]).map(([fb, cnt]) => (
                <span key={fb} className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full border text-[11px] font-semibold ${FEEDBACK_STYLES[fb]}`}>
                  {FEEDBACK_LABELS[fb]}: {cnt}
                </span>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      {/* Campaign table */}
      <Card className="glass border-white/10">
        <CardHeader className="pb-3">
          <div className="flex items-center justify-between gap-3 flex-wrap">
            <CardTitle className="text-xs font-semibold text-muted-foreground uppercase tracking-wider flex items-center gap-2">
              <Users className="h-3.5 w-3.5" />
              Campaigns {list?.total !== undefined && `- ${list.total} total`}
            </CardTitle>
            {/* Status filter */}
            <div className="flex items-center gap-1.5">
              {(["", "pending", "approved", "rejected", "sent"] as const).map(s => (
                <button
                  key={s || "all"}
                  onClick={() => { setStatusFilter(s); setPage(1); }}
                  className={`px-2.5 py-1 rounded-lg text-xs font-medium transition-colors ${
                    statusFilter === s
                      ? "bg-teal-500/20 text-teal-400 border border-teal-500/30"
                      : "text-muted-foreground hover:text-foreground hover:bg-white/5"
                  }`}
                >
                  {s === "" ? "All" : STATUS_LABELS[s as CampaignStatus]}
                </button>
              ))}
            </div>
          </div>
        </CardHeader>
        <CardContent className="p-0">
          {/* Table header */}
          <div className="grid grid-cols-[1.4fr_0.8fr_1fr_1.4fr_1fr_0.8fr] gap-3 px-4 py-2.5 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground border-b border-white/10 bg-white/[0.02]">
            <span>Subscriber</span>
            <span>Risk</span>
            <span>Strategy</span>
            <span>Churn Reason</span>
            <span>Status</span>
            <span>Action</span>
          </div>

          {listLoading ? (
            <div className="space-y-0">
              {[1,2,3,4,5].map(i => (
                <div key={i} className="px-4 py-3 border-b border-white/5">
                  <Skeleton className="h-5 w-full" />
                </div>
              ))}
            </div>
          ) : (list?.items?.length ?? 0) === 0 ? (
            <div className="py-16 text-center space-y-3">
              <Mail className="h-8 w-8 text-muted-foreground/30 mx-auto" />
              <p className="text-sm text-muted-foreground">No campaigns yet.</p>
              <p className="text-xs text-muted-foreground/60">
                Click &quot;Generate Campaigns&quot; to create personalised emails for high-risk customers.
              </p>
            </div>
          ) : (
            <div>
              {list!.items.map(c => (
                <CampaignRow key={c.id} campaign={c} onSelect={setSelected} />
              ))}
            </div>
          )}

          {/* Pagination */}
          {(totalPages > 1) && (
            <div className="flex items-center justify-between px-4 py-3 border-t border-white/10">
              <span className="text-xs text-muted-foreground">
                Page {page} of {totalPages}
              </span>
              <div className="flex items-center gap-1.5">
                <button
                  disabled={page <= 1}
                  onClick={() => setPage(p => p - 1)}
                  className="p-1.5 rounded-lg text-muted-foreground hover:text-foreground hover:bg-white/5 disabled:opacity-40 transition-colors"
                >
                  <ChevronLeft className="h-3.5 w-3.5" />
                </button>
                <button
                  disabled={page >= totalPages}
                  onClick={() => setPage(p => p + 1)}
                  className="p-1.5 rounded-lg text-muted-foreground hover:text-foreground hover:bg-white/5 disabled:opacity-40 transition-colors"
                >
                  <ChevronRight className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      {/* How it works */}
      <Card className="glass border-white/10">
        <CardContent className="p-5">
          <div className="flex items-center gap-2 mb-4">
            <Zap className="h-3.5 w-3.5 text-violet-400" />
            <span className="text-xs font-semibold text-foreground">How the Feedback Loop Works</span>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {[
              {
                step: "1",
                title: "AI Generates Email",
                desc: "TelCortex AI analyses each customer's churn risk and crafts a personalised retention offer using Qwen3 LLM.",
                color: "text-violet-400",
                bg: "bg-violet-500/10 border-violet-500/20",
              },
              {
                step: "2",
                title: "Manager Approves",
                desc: "Telecom manager reviews, edits if needed, and approves or rejects each email before it reaches the customer.",
                color: "text-emerald-400",
                bg: "bg-emerald-500/10 border-emerald-500/20",
              },
              {
                step: "3",
                title: "Feedback Improves Model",
                desc: "After sending, record whether the customer accepted the offer or churned. This signal is tracked to improve future predictions.",
                color: "text-blue-400",
                bg: "bg-blue-500/10 border-blue-500/20",
              },
            ].map(({ step, title, desc, color, bg }) => (
              <div key={step} className={`rounded-xl border p-4 ${bg}`}>
                <div className={`text-xs font-bold mb-2 ${color}`}>Step {step}</div>
                <p className="text-sm font-semibold text-foreground mb-1.5">{title}</p>
                <p className="text-xs text-muted-foreground leading-relaxed">{desc}</p>
              </div>
            ))}
          </div>
        </CardContent>
      </Card>

      {/* Modal */}
      {selected && (
        <EmailPreviewModal
          campaign={selected}
          onClose={() => setSelected(null)}
          onApprove={handleApprove}
          onReject={handleReject}
          onSend={handleSend}
          onEdit={handleEdit}
          onFeedback={handleFeedback}
          actionLoading={actionLoading}
        />
      )}
    </div>
  );
}
