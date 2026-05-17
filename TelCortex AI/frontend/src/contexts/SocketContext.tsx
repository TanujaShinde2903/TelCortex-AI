"use client";

import { createContext, useContext, useEffect, useState, useCallback, useRef, type ReactNode } from "react";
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

interface SocketContextValue {
  connected: boolean;
  agentEvents: AgentEvent[];
  batchProgress: BatchEvent | null;
  alerts: AlertEvent[];
  tickets: TicketEvent[];
  streamState: StreamState;
  clearEvents: () => void;
  socket: Socket | null;
}

const SocketContext = createContext<SocketContextValue | null>(null);

export function SocketProvider({ children }: { children: ReactNode }) {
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
      if (data.alert) {
        window.dispatchEvent(new CustomEvent("TelCortex:alert", { detail: data }));
      }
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

    // Multi-CDR fraud velocity findings - inject into agentEvents stream
    socket.on("velocity_event", (data: { type: string; batch_id?: string; alerts_created?: number; by_type?: Record<string, number> }) => {
      if (data.type === "velocity_completed" && (data.alerts_created ?? 0) > 0) {
        const byType = data.by_type ?? {};
        const parts: string[] = [];
        if (byType.sim_box) parts.push(`${byType.sim_box} SIM-box`);
        if (byType.wangiri) parts.push(`${byType.wangiri} Wangiri`);
        if (byType.imei_sharing) parts.push(`${byType.imei_sharing} IMEI-sharing`);
        const detail = parts.join(", ") || "patterns";
        const event: AgentEvent = {
          type: "agent_completed",
          agent_type: "fraud_detection",
          batch_id: data.batch_id,
          risk_score: 90,
          findings_count: data.alerts_created ?? 0,
          engine: "velocity",
          timestamp: Date.now() / 1000,
        };
        setAgentEvents((prev) => [event, ...prev].slice(0, 200));
        window.dispatchEvent(new CustomEvent("TelCortex:velocity", { detail: { ...data, summary: detail } }));
      }
    });

    // Auto-executed action events → custom DOM event for LiveAutomationFeed
    socket.on("action_event", (data: { type: string; action?: { auto_approved?: boolean; action_type?: string } }) => {
      if (data.type === "action_executed" && data.action?.auto_approved) {
        window.dispatchEvent(new CustomEvent("TelCortex:auto_action", { detail: data.action }));
      }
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

  return (
    <SocketContext.Provider
      value={{
        connected,
        agentEvents,
        batchProgress,
        alerts,
        tickets,
        streamState,
        clearEvents,
        socket: socketRef.current,
      }}
    >
      {children}
    </SocketContext.Provider>
  );
}

export function useSocketContext() {
  const ctx = useContext(SocketContext);
  if (!ctx) throw new Error("useSocketContext must be used within SocketProvider");
  return ctx;
}
