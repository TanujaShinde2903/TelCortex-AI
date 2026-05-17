"use client";

import { useEffect, useState, useMemo } from "react";
import { createColumnHelper } from "@tanstack/react-table";
import { Database, Phone, PhoneOff, PhoneForwarded, MessageSquare, Globe, CheckCircle2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import DataTable from "@/components/ui/data-table";
import { useApi } from "@/hooks/useApi";
import { formatDuration } from "@/lib/utils";

interface CDRRow {
  id: number;
  caller_number: string;
  callee_number: string;
  call_type: string;
  duration_seconds: number;
  cell_tower_id: string;
  signal_strength: number;
  call_quality_score: number;
  billing_amount: number;
  status: string;
  is_international: boolean;
  batch_id: string | null;
  created_at: string;
}

interface CDRResponse {
  items: CDRRow[];
  total: number;
  page: number;
  pages: number;
}

const callTypeIcons: Record<string, React.ElementType> = {
  voice: Phone,
  sms: MessageSquare,
  data: Globe,
  voicemail: PhoneForwarded,
};

const statusStyles: Record<string, string> = {
  completed: "bg-emerald-500/20 text-emerald-300",
  dropped: "bg-red-500/20 text-red-300",
  failed: "bg-red-500/20 text-red-300",
  in_progress: "bg-amber-500/20 text-amber-300",
};

const col = createColumnHelper<CDRRow>();

interface CDRTableProps {
  refreshKey: number;
  onCDRClick?: (cdr: CDRRow) => void;
}

export default function CDRTable({ refreshKey, onCDRClick }: CDRTableProps) {
  const { data, loading, execute } = useApi<CDRResponse>();
  const [typeFilter, setTypeFilter] = useState<string>("all");
  const [statusFilter, setStatusFilter] = useState<string>("all");

  useEffect(() => { execute("/api/cdr/records?per_page=100"); }, [execute, refreshKey]);

  const columns = useMemo(() => [
    col.accessor("id", {
      header: "ID",
      size: 60,
      cell: ({ getValue }) => <span className="font-mono text-muted-foreground">#{getValue()}</span>,
    }),
    col.accessor("caller_number", {
      header: "Caller",
      size: 120,
      cell: ({ getValue }) => <span className="font-mono">{getValue()}</span>,
    }),
    col.accessor("callee_number", {
      header: "Callee",
      size: 120,
      cell: ({ getValue }) => <span className="font-mono">{getValue()}</span>,
    }),
    col.accessor("call_type", {
      header: "Type",
      size: 80,
      cell: ({ getValue }) => {
        const t = getValue();
        const Icon = callTypeIcons[t] || Phone;
        return (
          <div className="flex items-center gap-1.5">
            <Icon className="h-3.5 w-3.5 text-muted-foreground" />
            <span className="capitalize">{t}</span>
          </div>
        );
      },
    }),
    col.accessor("duration_seconds", {
      header: "Duration",
      size: 80,
      cell: ({ getValue }) => <span>{formatDuration(getValue())}</span>,
    }),
    col.accessor("cell_tower_id", {
      header: "Tower",
      size: 90,
      cell: ({ getValue }) => <span className="font-mono text-muted-foreground text-[10px]">{getValue()}</span>,
    }),
    col.accessor("signal_strength", {
      header: "Signal",
      size: 70,
      cell: ({ getValue }) => {
        const s = getValue();
        const color = s > -70 ? "text-emerald-400" : s > -85 ? "text-amber-400" : "text-red-400";
        return <span className={`font-mono ${color}`}>{s} dBm</span>;
      },
    }),
    col.accessor("call_quality_score", {
      header: "Quality",
      size: 70,
      cell: ({ getValue }) => {
        const q = getValue();
        const color = q >= 4 ? "text-emerald-400" : q >= 3 ? "text-amber-400" : "text-red-400";
        return <span className={`font-semibold ${color}`}>{q}/5</span>;
      },
    }),
    col.accessor("billing_amount", {
      header: "Billing",
      size: 80,
      cell: ({ getValue }) => <span className="font-mono">${getValue().toFixed(2)}</span>,
    }),
    col.accessor("status", {
      header: "Status",
      size: 90,
      cell: ({ getValue }) => {
        const s = getValue();
        const Icon = s === "dropped" || s === "failed" ? PhoneOff : CheckCircle2;
        return (
          <Badge className={`${statusStyles[s] || ""} text-[10px] gap-1`}>
            <Icon className="h-2.5 w-2.5" />
            {s}
          </Badge>
        );
      },
    }),
    col.accessor("is_international", {
      header: "Intl",
      size: 50,
      cell: ({ getValue }) => getValue() ? (
        <Globe className="h-3.5 w-3.5 text-blue-400" />
      ) : (
        <span className="text-muted-foreground/40">—</span>
      ),
    }),
  ], []);

  const records = data?.items || [];

  const filtered = useMemo(() => {
    let result = records;
    if (typeFilter !== "all") result = result.filter((r) => r.call_type === typeFilter);
    if (statusFilter !== "all") result = result.filter((r) => r.status === statusFilter);
    return result;
  }, [records, typeFilter, statusFilter]);

  const filterToolbar = (
    <>
      <select
        value={typeFilter}
        onChange={(e) => setTypeFilter(e.target.value)}
        className="h-8 px-2.5 text-xs rounded-lg border border-border/50 bg-muted/30 text-foreground focus:outline-none focus:ring-1 focus:ring-primary/40"
      >
        <option value="all">All Types</option>
        <option value="voice">Voice</option>
        <option value="sms">SMS</option>
        <option value="data">Data</option>
        <option value="voicemail">Voicemail</option>
      </select>
      <select
        value={statusFilter}
        onChange={(e) => setStatusFilter(e.target.value)}
        className="h-8 px-2.5 text-xs rounded-lg border border-border/50 bg-muted/30 text-foreground focus:outline-none focus:ring-1 focus:ring-primary/40"
      >
        <option value="all">All Status</option>
        <option value="completed">Completed</option>
        <option value="dropped">Dropped</option>
        <option value="failed">Failed</option>
      </select>
    </>
  );

  return (
    <DataTable
      columns={columns}
      data={filtered}
      loading={loading && !data}
      emptyMessage="No CDR records found"
      emptyIcon={<Database className="h-8 w-8 opacity-30" />}
      toolbar={filterToolbar}
      onRowClick={onCDRClick}
      pageSize={50}
    />
  );
}
