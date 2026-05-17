"use client";

import { useEffect, useState, useCallback } from "react";
import {
  Ban, Truck, Wrench, Network, Receipt, ClipboardCheck, BadgeIndianRupee,
  Gift, ShieldAlert, Loader2, CheckCircle2, ListChecks, Sparkles,
} from "lucide-react";
import { API_URL } from "@/lib/utils";
import { toast } from "sonner";

export type RemediationOption = {
  type: string;
  label: string;
  category: string;
  description: string;
};

export type RemediationHistoryItem = {
  id: number;
  alert_id: number;
  action_type: string;
  status: string;
  details?: Record<string, unknown> | null;
  approved_by?: string | null;
  executed_at?: string | null;
  created_at?: string | null;
};

const ACTION_ICONS: Record<string, React.ElementType> = {
  block_sim: Ban,
  block_number: ShieldAlert,
  dispatch_field_tech: Truck,
  schedule_maintenance: Wrench,
  reroute_traffic: Network,
  hold_billing: Receipt,
  audit_subscriber: ClipboardCheck,
  compensate_customer: BadgeIndianRupee,
  offer_retention: Gift,
  escalate_priority: ShieldAlert,
};

const CATEGORY_STYLES: Record<string, string> = {
  fraud: "border-red-500/40 bg-red-500/10 hover:bg-red-500/20 text-red-300",
  network: "border-amber-500/40 bg-amber-500/10 hover:bg-amber-500/20 text-amber-200",
  revenue: "border-emerald-500/40 bg-emerald-500/10 hover:bg-emerald-500/20 text-emerald-300",
  qos: "border-sky-500/40 bg-sky-500/10 hover:bg-sky-500/20 text-sky-300",
  churn: "border-violet-500/40 bg-violet-500/10 hover:bg-violet-500/20 text-violet-300",
};

interface Props {
  /** "alerts" or "tickets" */
  resourceType: "alerts" | "tickets";
  /** alert id or ticket id */
  resourceId: number;
  /** notify the parent that the underlying alert/ticket changed */
  onActionExecuted?: () => void;
  /** auto-close the dialog after a successful action */
  onAutoClose?: () => void;
}

export default function RemediationActions({
  resourceType,
  resourceId,
  onActionExecuted,
  onAutoClose,
}: Props) {
  const [available, setAvailable] = useState<RemediationOption[]>([]);
  const [history, setHistory] = useState<RemediationHistoryItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [executingType, setExecutingType] = useState<string | null>(null);
  const [resolved, setResolved] = useState(false);

  const fetchActions = useCallback(async () => {
    setLoading(true);
    try {
      const r = await fetch(`${API_URL}/api/${resourceType}/${resourceId}/actions`);
      const j = await r.json();
      const data = j.data ?? {};
      setAvailable(data.available ?? []);
      setHistory(data.history ?? []);
      setResolved(Boolean(data.alert_resolved || data.ticket_resolved));
    } catch {
      // soft-fail; the rest of the dialog still renders
    } finally {
      setLoading(false);
    }
  }, [resourceType, resourceId]);

  useEffect(() => {
    fetchActions();
  }, [fetchActions]);

  const takeAction = async (option: RemediationOption) => {
    setExecutingType(option.type);
    try {
      const r = await fetch(`${API_URL}/api/${resourceType}/${resourceId}/take-action`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action_type: option.type }),
      });
      const j = await r.json();
      if (!r.ok || j.status === "error") {
        toast.error(j.message || `Failed to run ${option.label}`);
        return;
      }
      const summary = j.message || `${option.label} executed`;
      toast.success(summary);
      onActionExecuted?.();
      setTimeout(() => onAutoClose?.(), 600);
    } catch {
      toast.error(`Failed to run ${option.label}`);
    } finally {
      setExecutingType(null);
    }
  };

  return (
    <div className="space-y-3 rounded-lg border border-border bg-muted/20 p-3">
      <div className="flex items-center justify-between">
        <h5 className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
          <Sparkles className="h-3 w-3" /> Recommended Actions
        </h5>
        {resolved && (
          <span className="flex items-center gap-1 text-[10px] text-emerald-400">
            <CheckCircle2 className="h-3 w-3" /> Resolved
          </span>
        )}
      </div>

      {loading ? (
        <div className="flex items-center gap-2 py-2 text-xs text-muted-foreground">
          <Loader2 className="h-3 w-3 animate-spin" /> Loading recommendations…
        </div>
      ) : available.length === 0 ? (
        <p className="text-xs text-muted-foreground">
          {resolved
            ? "This issue has already been remediated."
            : "No automated remediation available — escalate manually."}
        </p>
      ) : (
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
          {available.map((opt) => {
            const Icon = ACTION_ICONS[opt.type] || Sparkles;
            const cls = CATEGORY_STYLES[opt.category] || "border-border bg-muted hover:bg-muted/60 text-foreground";
            const busy = executingType === opt.type;
            return (
              <button
                key={opt.type}
                type="button"
                onClick={() => takeAction(opt)}
                disabled={!!executingType || resolved}
                className={`group flex w-full items-start gap-2 rounded-md border px-3 py-2 text-left transition disabled:cursor-not-allowed disabled:opacity-60 ${cls}`}
                title={opt.description}
              >
                <span className="mt-0.5">
                  {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Icon className="h-4 w-4" />}
                </span>
                <span className="flex-1 min-w-0">
                  <span className="block text-xs font-semibold leading-tight">{opt.label}</span>
                  <span className="mt-0.5 block text-[10px] leading-snug opacity-80">
                    {opt.description}
                  </span>
                </span>
              </button>
            );
          })}
        </div>
      )}

      {history.length > 0 && (
        <div className="space-y-1.5 border-t border-border pt-2">
          <h6 className="flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
            <ListChecks className="h-3 w-3" /> Action History
          </h6>
          <ul className="space-y-1">
            {history.map((h) => {
              const summary = (h.details as { summary?: string } | null | undefined)?.summary;
              const Icon = ACTION_ICONS[h.action_type] || Sparkles;
              return (
                <li key={h.id} className="flex items-start gap-2 text-[11px]">
                  <Icon className="mt-0.5 h-3 w-3 text-muted-foreground" />
                  <div className="flex-1">
                    <p className="text-foreground">{summary || h.action_type.replace(/_/g, " ")}</p>
                    <p className="text-[10px] text-muted-foreground">
                      by {h.approved_by || "operator"}
                      {h.executed_at && ` · ${new Date(h.executed_at).toLocaleString()}`}
                    </p>
                  </div>
                </li>
              );
            })}
          </ul>
        </div>
      )}

    </div>
  );
}
