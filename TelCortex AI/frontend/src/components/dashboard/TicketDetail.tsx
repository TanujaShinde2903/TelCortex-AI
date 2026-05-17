"use client";

import { useState } from "react";
import {
  Shield, Wifi, DollarSign, Activity, Ticket,
  Clock, CheckCircle2, Loader2, ArrowRight,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import SlideOver from "@/components/ui/slide-over";
import { toast } from "sonner";
import { API_URL } from "@/lib/utils";
import RemediationActions from "@/components/dashboard/RemediationActions";

interface TicketData {
  id: number;
  ticket_number: string;
  title: string;
  description?: string;
  assigned_team: string;
  priority: string;
  status: string;
  resolution_notes: string | null;
  created_at: string;
  resolved_at: string | null;
}

const teamLabels: Record<string, string> = {
  network_ops: "Network Ops",
  fraud_team: "Fraud Team",
  revenue_assurance: "Revenue Assurance",
  qos_team: "QoS Team",
};

const teamIcons: Record<string, React.ElementType> = {
  network_ops: Wifi,
  fraud_team: Shield,
  revenue_assurance: DollarSign,
  qos_team: Activity,
};

const priorityColors: Record<string, string> = {
  P1: "bg-red-500/20 text-red-300",
  P2: "bg-orange-500/20 text-orange-300",
  P3: "bg-yellow-500/20 text-yellow-300",
  P4: "bg-blue-500/20 text-blue-300",
};

const statusColors: Record<string, string> = {
  open: "bg-red-500/20 text-red-300",
  in_progress: "bg-amber-500/20 text-amber-300",
  resolved: "bg-emerald-500/20 text-emerald-300",
  closed: "bg-muted text-muted-foreground",
};

interface TicketDetailProps {
  ticket: TicketData | null;
  open: boolean;
  onClose: () => void;
  onUpdate?: () => void;
}

export default function TicketDetail({ ticket, open, onClose, onUpdate }: TicketDetailProps) {
  const [notes, setNotes] = useState("");
  const [acting, setActing] = useState(false);

  if (!ticket) return null;

  const TeamIcon = teamIcons[ticket.assigned_team] || Ticket;

  const handleResolve = async () => {
    setActing(true);
    try {
      await fetch(`${API_URL}/api/tickets/${ticket.id}/resolve`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ notes: notes || "Resolved from dashboard" }),
      });
      toast.success("Ticket resolved");
      setNotes("");
      onUpdate?.();
      onClose();
    } catch { toast.error("Failed to resolve ticket"); }
    finally { setActing(false); }
  };

  const handleStatusChange = async (newStatus: string) => {
    setActing(true);
    try {
      await fetch(`${API_URL}/api/tickets/${ticket.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status: newStatus }),
      });
      toast.success(`Status changed to ${newStatus.replace("_", " ")}`);
      onUpdate?.();
    } catch { toast.error("Failed to update ticket"); }
    finally { setActing(false); }
  };

  const canResolve = ticket.status !== "resolved" && ticket.status !== "closed";
  const canProgress = ticket.status === "open";

  return (
    <SlideOver
      open={open}
      onClose={onClose}
      title="Ticket Details"
      footer={
        canResolve ? (
          <div className="space-y-3">
            <textarea
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Resolution notes (optional)..."
              className="w-full text-xs rounded-lg bg-muted/50 border border-border/30 p-2.5 text-foreground placeholder:text-muted-foreground resize-none h-16 focus:outline-none focus:ring-1 focus:ring-primary/50"
            />
            <div className="flex gap-2">
              {canProgress && (
                <Button size="sm" variant="outline" className="text-xs gap-1" onClick={() => handleStatusChange("in_progress")} disabled={acting}>
                  <ArrowRight className="h-3 w-3" /> In Progress
                </Button>
              )}
              <Button size="sm" className="text-xs gap-1" onClick={handleResolve} disabled={acting}>
                {acting ? <Loader2 className="h-3 w-3 animate-spin" /> : <CheckCircle2 className="h-3 w-3" />}
                Resolve
              </Button>
            </div>
          </div>
        ) : undefined
      }
    >
      <div className="space-y-5">
        {/* Header */}
        <div className="space-y-3">
          <div className="flex items-start gap-3">
            <div className="p-2 rounded-lg bg-cyan-500/15">
              <TeamIcon className="h-5 w-5 text-cyan-400" />
            </div>
            <div className="flex-1">
              <p className="text-[11px] font-mono text-muted-foreground">{ticket.ticket_number}</p>
              <h4 className="text-sm font-semibold text-foreground mt-0.5">{ticket.title}</h4>
              <div className="flex items-center gap-2 mt-1.5">
                <Badge className={`text-[10px] ${priorityColors[ticket.priority] || ""}`}>
                  {ticket.priority}
                </Badge>
                <Badge className={`text-[10px] ${statusColors[ticket.status] || ""}`}>
                  {ticket.status.replace("_", " ")}
                </Badge>
              </div>
            </div>
          </div>
        </div>

        {/* Recommended Actions (one-click remediation) */}
        <RemediationActions
          resourceType="tickets"
          resourceId={ticket.id}
          onActionExecuted={() => onUpdate?.()}
          onAutoClose={onClose}
        />

        {/* Details */}
        <div className="space-y-1.5">
          <h5 className="text-[11px] font-semibold text-muted-foreground uppercase tracking-wider">Details</h5>
          <div className="grid grid-cols-2 gap-x-4 gap-y-2 text-xs">
            <div>
              <span className="text-muted-foreground block">Assigned Team</span>
              <span className="font-medium">{teamLabels[ticket.assigned_team] || ticket.assigned_team}</span>
            </div>
            <div>
              <span className="text-muted-foreground block">Priority</span>
              <span className="font-medium">{ticket.priority}</span>
            </div>
            <div>
              <span className="text-muted-foreground block">Status</span>
              <span className="font-medium">{ticket.status.replace("_", " ")}</span>
            </div>
            <div>
              <span className="text-muted-foreground block">Created</span>
              <span className="font-medium">{new Date(ticket.created_at).toLocaleString()}</span>
            </div>
          </div>
        </div>

        {/* Timeline */}
        <div className="space-y-1.5">
          <h5 className="text-[11px] font-semibold text-muted-foreground uppercase tracking-wider">Timeline</h5>
          <div className="space-y-2 text-xs">
            <div className="flex items-center gap-2">
              <Clock className="h-3 w-3 text-muted-foreground" />
              <span>Created</span>
              <span className="ml-auto text-muted-foreground">{new Date(ticket.created_at).toLocaleString()}</span>
            </div>
            {ticket.resolved_at && (
              <div className="flex items-center gap-2">
                <CheckCircle2 className="h-3 w-3 text-emerald-400" />
                <span>Resolved</span>
                <span className="ml-auto text-muted-foreground">{new Date(ticket.resolved_at).toLocaleString()}</span>
              </div>
            )}
          </div>
        </div>

        {/* Resolution notes */}
        {ticket.resolution_notes && (
          <div className="space-y-1.5">
            <h5 className="text-[11px] font-semibold text-muted-foreground uppercase tracking-wider">Resolution Notes</h5>
            <p className="text-xs text-foreground/90 bg-muted/30 rounded-lg p-3">{ticket.resolution_notes}</p>
          </div>
        )}
      </div>
    </SlideOver>
  );
}
