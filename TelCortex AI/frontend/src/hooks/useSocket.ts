"use client";

import { useEffect, useState, useCallback, useRef } from "react";
import { getSocket, disconnectSocket } from "@/lib/socket";
import type { Socket } from "socket.io-client";

export interface AgentEvent {
  type: string;
  agent_type?: string;
  cdr_id?: number;
  batch_id?: string;
  risk_score?: number;
  findings_count?: number;
  engine?: string;
  processing_time_ms?: number;
  error?: string;
  agent_count?: number;
  timestamp: number;
}

export interface BatchEvent {
  type: string;
  batch_id: string;
  total?: number;
  processed?: number;
  errors?: number;
  progress_pct?: number;
  timestamp: number;
}

export interface AlertEvent {
  type: string;
  alert?: {
    id: number;
    agent_type: string;
    severity: string;
    title: string;
    description: string;
    cdr_id: number;
    created_at: string;
  };
  batch_id?: string;
  count?: number;
  timestamp: number;
}

export interface StreamEvent {
  type: "stream_started" | "stream_stopped" | "cdr_generated";
  batch_id?: string;
  rate?: number;
  seq?: number;
  records_generated?: number;
  cdr?: Record<string, unknown>;
  timestamp: number;
}

export interface TicketEvent {
  type: "ticket_created" | "tickets_batch";
  ticket?: {
    id: number;
    ticket_number: string;
    title: string;
    assigned_team: string;
    priority: string;
    status: string;
  };
  batch_id?: string;
  count?: number;
  timestamp: number;
}

export interface StreamState {
  running: boolean;
  batch_id: string | null;
  records_generated: number;
  rate: number;
}

export function useSocket() {
  const [connected, setConnected] = useState(false);
  const [agentEvents, setAgentEvents] = useState<AgentEvent[]>([]);
  const [batchProgress, setBatchProgress] = useState<BatchEvent | null>(null);
  const [alerts, setAlerts] = useState<AlertEvent[]>([]);
  const [tickets, setTickets] = useState<TicketEvent[]>([]);
  const [streamState, setStreamState] = useState<StreamState>({
    running: false,
    batch_id: null,
    records_generated: 0,
    rate: 1,
  });
  const socketRef = useRef<Socket | null>(null);

  useEffect(() => {
    const socket = getSocket();
    socketRef.current = socket;

    socket.on("connect", () => setConnected(true));
    socket.on("disconnect", () => setConnected(false));
    socket.on("connect_error", () => setConnected(false));

    socket.on("agent_event", (data: AgentEvent) => {
      setAgentEvents((prev) => [data, ...prev].slice(0, 200));
    });

    socket.on("batch_event", (data: BatchEvent) => {
      setBatchProgress(data);
    });

    socket.on("alert_event", (data: AlertEvent) => {
      setAlerts((prev) => [data, ...prev].slice(0, 100));
    });

    socket.on("stream_event", (data: StreamEvent) => {
      if (data.type === "stream_started") {
        setStreamState({
          running: true,
          batch_id: data.batch_id ?? null,
          records_generated: 0,
          rate: data.rate ?? 1,
        });
      } else if (data.type === "stream_stopped") {
        setStreamState((prev) => ({ ...prev, running: false, records_generated: data.records_generated ?? prev.records_generated }));
      } else if (data.type === "cdr_generated") {
        setStreamState((prev) => ({ ...prev, records_generated: data.seq ?? prev.records_generated + 1 }));
      }
    });

    socket.on("ticket_event", (data: TicketEvent) => {
      setTickets((prev) => [data, ...prev].slice(0, 100));
    });

    return () => {
      disconnectSocket();
    };
  }, []);

  const clearEvents = useCallback(() => {
    setAgentEvents([]);
    setBatchProgress(null);
    setAlerts([]);
    setTickets([]);
  }, []);

  return {
    connected,
    agentEvents,
    batchProgress,
    alerts,
    tickets,
    streamState,
    clearEvents,
    socket: socketRef.current,
  };
}
