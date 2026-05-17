"use client";

import { useState, useRef, useEffect, useCallback } from "react";
import { Send, Bot, User, Loader2, AlertTriangle, RotateCcw } from "lucide-react";
import { apiFetch } from "@/lib/utils";

interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  timestamp?: number;
}

interface ChatResponse {
  session_id: string;
  message: string;
  intent: string;
  suggested_actions: string[];
  timestamp: string;
}

const QUICK_ACTIONS = [
  { label: "Check Balance", message: "What is my current balance?" },
  { label: "Data Usage", message: "Show me my data usage" },
  { label: "Network Status", message: "How is the network in my area?" },
  { label: "Report Issue", message: "I want to report a problem" },
  { label: "Plan Info", message: "Tell me about available plans" },
  { label: "Check SIM status", message: "Check SIM status" },
  { label: "Block SIM", message: "Block SIM" },
  { label: "Order eSIM", message: "Order eSIM" },
];

const SIM_AWAITING_INTENTS = new Set(["sim_status", "sim_block", "sim_esim", "sim_help", "sim_collect_phone"]);

export default function ChatbotPage() {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [sessionId, setSessionId] = useState("");
  const [suggestions, setSuggestions] = useState<string[]>([]);
  const [lastIntent, setLastIntent] = useState("");
  const scrollRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
  }, [messages]);

  const sendMessage = useCallback(async (text: string) => {
    if (!text.trim() || loading) return;

    setMessages((prev) => [...prev, { role: "user", content: text.trim(), timestamp: Date.now() / 1000 }]);
    setInput("");
    setLoading(true);

    try {
      const res = await apiFetch<ChatResponse>("/api/chatbot/message", {
        method: "POST",
        body: JSON.stringify({ message: text.trim(), session_id: sessionId }),
      });

      if (res.data.session_id && !sessionId) setSessionId(res.data.session_id);
      if (res.data.intent) setLastIntent(res.data.intent);

      setMessages((prev) => [...prev, {
        role: "assistant",
        content: res.data.message,
        timestamp: Date.now() / 1000,
      }]);

      if (res.data.suggested_actions?.length) setSuggestions(res.data.suggested_actions);
    } catch {
      setMessages((prev) => [...prev, {
        role: "assistant",
        content: "Sorry, something went wrong. Please try again.",
        timestamp: Date.now() / 1000,
      }]);
    } finally {
      setLoading(false);
    }
  }, [loading, sessionId]);

  const handleEscalate = useCallback(async () => {
    if (!sessionId) return;
    setLoading(true);
    try {
      const res = await apiFetch<{ message: string }>("/api/chatbot/escalate", {
        method: "POST",
        body: JSON.stringify({
          session_id: sessionId,
          issue_summary: messages.filter((m) => m.role === "user").pop()?.content || "",
        }),
      });
      setMessages((prev) => [...prev, { role: "assistant", content: res.data.message, timestamp: Date.now() / 1000 }]);
    } catch {
      setMessages((prev) => [...prev, { role: "assistant", content: "Failed to escalate. Please try again.", timestamp: Date.now() / 1000 }]);
    } finally {
      setLoading(false);
    }
  }, [sessionId, messages]);

  const resetChat = () => {
    setMessages([]);
    setSessionId("");
    setSuggestions([]);
    setLastIntent("");
  };

  return (
    <div className="h-[calc(100vh-56px)] -m-3 md:-m-4 lg:-m-6 flex flex-col">
      {/* Header */}
      <div className="flex items-center justify-between px-6 py-3 border-b border-border/40 bg-gradient-to-r from-teal-500/5 to-blue-500/5">
        <div className="flex items-center gap-3">
          <div className="p-2 rounded-xl bg-gradient-to-br from-teal-500/20 to-blue-500/20 border border-teal-500/30">
            <Bot className="h-5 w-5 text-teal-400" />
          </div>
          <div>
            <h2 className="text-sm font-semibold text-foreground">Customer Support Chat</h2>
            <p className="text-[10px] text-muted-foreground">AI-powered assistant for subscriber inquiries</p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          {sessionId && (
            <button
              onClick={handleEscalate}
              disabled={loading}
              className="flex items-center gap-1.5 text-[11px] px-3 py-1.5 rounded-lg border border-amber-500/20 bg-amber-500/5 text-amber-400 hover:bg-amber-500/15 transition-colors"
            >
              <AlertTriangle className="h-3 w-3" />
              Escalate
            </button>
          )}
          <button
            onClick={resetChat}
            className="flex items-center gap-1.5 text-[11px] px-3 py-1.5 rounded-lg border border-border/30 text-muted-foreground hover:text-foreground hover:bg-muted/40 transition-colors"
          >
            <RotateCcw className="h-3 w-3" />
            New Chat
          </button>
        </div>
      </div>

      {/* Messages area */}
      <div ref={scrollRef} className="flex-1 overflow-y-auto px-6 py-4 space-y-4">
        {messages.length === 0 && (
          <div className="flex flex-col items-center justify-center h-full gap-6">
            <div className="w-16 h-16 rounded-2xl bg-gradient-to-br from-teal-500/20 to-blue-500/20 border border-teal-500/20 flex items-center justify-center">
              <Bot className="h-8 w-8 text-teal-400" />
            </div>
            <div className="text-center">
              <h3 className="text-lg font-semibold text-foreground mb-1">Welcome to TelCortex Support</h3>
              <p className="text-sm text-muted-foreground">Ask me anything about your account, network, or billing</p>
            </div>
            <div className="grid grid-cols-2 md:grid-cols-3 gap-2 max-w-lg">
              {QUICK_ACTIONS.map((qa) => (
                <button
                  key={qa.label}
                  onClick={() => sendMessage(qa.message)}
                  className="text-[12px] px-3 py-2 rounded-xl border border-border/30 bg-muted/20 text-muted-foreground hover:text-foreground hover:bg-muted/40 hover:border-teal-500/20 transition-all text-left"
                >
                  {qa.label}
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((msg, i) => (
          <div key={i} className={`flex gap-3 ${msg.role === "user" ? "justify-end" : "justify-start"} max-w-3xl ${msg.role === "user" ? "ml-auto" : "mr-auto"}`}>
            {msg.role === "assistant" && (
              <div className="shrink-0 w-8 h-8 rounded-full bg-gradient-to-br from-teal-500/20 to-blue-500/20 flex items-center justify-center mt-0.5">
                <Bot className="h-4 w-4 text-teal-400" />
              </div>
            )}
            <div
              className={`max-w-[75%] rounded-2xl px-4 py-3 text-[13px] leading-relaxed ${
                msg.role === "user"
                  ? "bg-teal-500/15 text-foreground border border-teal-500/20 rounded-br-md"
                  : "bg-muted/40 text-foreground border border-border/30 rounded-bl-md"
              }`}
            >
              <div className="whitespace-pre-wrap break-words" dangerouslySetInnerHTML={{
                __html: msg.content
                  .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
                  .replace(/\n/g, '<br/>')
              }} />
            </div>
            {msg.role === "user" && (
              <div className="shrink-0 w-8 h-8 rounded-full bg-muted/50 flex items-center justify-center mt-0.5">
                <User className="h-4 w-4 text-muted-foreground" />
              </div>
            )}
          </div>
        ))}

        {loading && (
          <div className="flex gap-3 max-w-3xl">
            <div className="shrink-0 w-8 h-8 rounded-full bg-gradient-to-br from-teal-500/20 to-blue-500/20 flex items-center justify-center">
              <Bot className="h-4 w-4 text-teal-400" />
            </div>
            <div className="bg-muted/40 border border-border/30 rounded-2xl rounded-bl-md px-4 py-3">
              <Loader2 className="h-4 w-4 text-teal-400 animate-spin" />
            </div>
          </div>
        )}
      </div>

      {/* Suggestions */}
      {suggestions.length > 0 && messages.length > 0 && (
        <div className="px-6 pb-2 flex flex-wrap gap-1.5">
          {suggestions.map((s) => (
            <button
              key={s}
              onClick={() => sendMessage(s)}
              className="text-[11px] px-3 py-1 rounded-full border border-teal-500/20 bg-teal-500/5 text-teal-400 hover:bg-teal-500/15 transition-colors"
            >
              {s}
            </button>
          ))}
        </div>
      )}

      {/* Input */}
      <div className="px-6 py-4 border-t border-border/40">
        <div className="flex items-center gap-3 max-w-3xl mx-auto bg-muted/20 rounded-xl px-4 py-2 border border-border/30 focus-within:border-teal-500/40 transition-colors">
          <input
            ref={inputRef}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendMessage(input); } }}
            placeholder={
              lastIntent === "sim_collect_phone" || SIM_AWAITING_INTENTS.has(lastIntent)
                ? "Enter your mobile number (e.g. 9876543210)…"
                : "Ask a question, or enter your mobile number for SIM queries…"
            }
            disabled={loading}
            className="flex-1 bg-transparent text-sm text-foreground placeholder:text-muted-foreground outline-none"
          />
          <button
            onClick={() => sendMessage(input)}
            disabled={!input.trim() || loading}
            className="p-2 rounded-lg bg-teal-500/15 text-teal-400 hover:bg-teal-500/25 disabled:opacity-30 transition-colors"
          >
            <Send className="h-4 w-4" />
          </button>
        </div>
      </div>
    </div>
  );
}
