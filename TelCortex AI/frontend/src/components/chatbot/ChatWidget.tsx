"use client";

import { useState, useRef, useEffect, useCallback } from "react";
import { MessageCircle, X, Send, User, Bot, AlertTriangle, Loader2 } from "lucide-react";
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

export default function ChatWidget() {
  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [sessionId, setSessionId] = useState("");
  const [suggestions, setSuggestions] = useState<string[]>([
    "Check my balance",
    "Report an issue",
    "Network status",
    "Speak to agent",
  ]);
  const scrollRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages]);

  useEffect(() => {
    if (open && inputRef.current) {
      inputRef.current.focus();
    }
  }, [open]);

  const sendMessage = useCallback(async (text: string) => {
    if (!text.trim() || loading) return;

    const userMsg: ChatMessage = { role: "user", content: text.trim(), timestamp: Date.now() / 1000 };
    setMessages((prev) => [...prev, userMsg]);
    setInput("");
    setLoading(true);

    try {
      const res = await apiFetch<ChatResponse>("/api/chatbot/message", {
        method: "POST",
        body: JSON.stringify({
          message: text.trim(),
          session_id: sessionId,
          subscriber_id: null,
        }),
      });

      if (res.data.session_id && !sessionId) {
        setSessionId(res.data.session_id);
      }

      const botMsg: ChatMessage = {
        role: "assistant",
        content: res.data.message,
        timestamp: Date.now() / 1000,
      };
      setMessages((prev) => [...prev, botMsg]);

      if (res.data.suggested_actions?.length) {
        setSuggestions(res.data.suggested_actions);
      }
    } catch {
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: "Sorry, I'm having trouble connecting. Please try again.", timestamp: Date.now() / 1000 },
      ]);
    } finally {
      setLoading(false);
    }
  }, [loading, sessionId]);

  const handleEscalate = useCallback(async () => {
    if (!sessionId) return;
    setLoading(true);
    try {
      const res = await apiFetch<{ ticket_number: string; message: string }>("/api/chatbot/escalate", {
        method: "POST",
        body: JSON.stringify({
          session_id: sessionId,
          issue_summary: messages.filter((m) => m.role === "user").pop()?.content || "",
        }),
      });
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: res.data.message, timestamp: Date.now() / 1000 },
      ]);
    } catch {
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: "Failed to create support ticket. Please try again.", timestamp: Date.now() / 1000 },
      ]);
    } finally {
      setLoading(false);
    }
  }, [sessionId, messages]);

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      sendMessage(input);
    }
  };

  return (
    <>
      {/* Floating button */}
      {!open && (
        <button
          onClick={() => setOpen(true)}
          className="fixed bottom-6 right-6 z-50 w-14 h-14 rounded-full bg-gradient-to-br from-teal-500 to-blue-600 text-white shadow-lg shadow-teal-500/25 hover:shadow-teal-500/40 hover:scale-105 transition-all flex items-center justify-center"
        >
          <MessageCircle className="h-6 w-6" />
        </button>
      )}

      {/* Chat panel */}
      {open && (
        <div className="fixed bottom-6 right-6 z-50 w-[380px] max-w-[calc(100vw-2rem)] h-[560px] max-h-[calc(100vh-6rem)] flex flex-col rounded-2xl border border-border/50 bg-card/95 backdrop-blur-xl shadow-2xl shadow-black/20 overflow-hidden">
          {/* Header */}
          <div className="flex items-center justify-between px-4 py-3 border-b border-border/40 bg-gradient-to-r from-teal-500/10 to-blue-500/10">
            <div className="flex items-center gap-2.5">
              <div className="p-1.5 rounded-lg bg-gradient-to-br from-teal-500/20 to-blue-500/20 border border-teal-500/30">
                <Bot className="h-4 w-4 text-teal-400" />
              </div>
              <div>
                <h3 className="text-sm font-semibold text-foreground">TelCortex Support</h3>
                <p className="text-[10px] text-muted-foreground">AI-powered customer assistant</p>
              </div>
            </div>
            <button onClick={() => setOpen(false)} className="p-1.5 rounded-lg hover:bg-muted/40 text-muted-foreground hover:text-foreground transition-colors">
              <X className="h-4 w-4" />
            </button>
          </div>

          {/* Messages */}
          <div ref={scrollRef} className="flex-1 overflow-y-auto px-4 py-3 space-y-3">
            {messages.length === 0 && (
              <div className="text-center py-8">
                <div className="mx-auto w-12 h-12 rounded-full bg-gradient-to-br from-teal-500/20 to-blue-500/20 flex items-center justify-center mb-3">
                  <Bot className="h-6 w-6 text-teal-400" />
                </div>
                <p className="text-sm font-medium text-foreground mb-1">Welcome to TelCortex!</p>
                <p className="text-xs text-muted-foreground">How can I help you today?</p>
              </div>
            )}

            {messages.map((msg, i) => (
              <div key={i} className={`flex gap-2 ${msg.role === "user" ? "justify-end" : "justify-start"}`}>
                {msg.role === "assistant" && (
                  <div className="shrink-0 w-7 h-7 rounded-full bg-gradient-to-br from-teal-500/20 to-blue-500/20 flex items-center justify-center mt-0.5">
                    <Bot className="h-3.5 w-3.5 text-teal-400" />
                  </div>
                )}
                <div
                  className={`max-w-[80%] rounded-2xl px-3.5 py-2.5 text-[13px] leading-relaxed ${
                    msg.role === "user"
                      ? "bg-teal-500/15 text-foreground border border-teal-500/20 rounded-br-md"
                      : "bg-muted/50 text-foreground border border-border/30 rounded-bl-md"
                  }`}
                >
                  <div className="whitespace-pre-wrap break-words prose-sm" dangerouslySetInnerHTML={{
                    __html: msg.content
                      .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
                      .replace(/\n/g, '<br/>')
                  }} />
                </div>
                {msg.role === "user" && (
                  <div className="shrink-0 w-7 h-7 rounded-full bg-muted/50 flex items-center justify-center mt-0.5">
                    <User className="h-3.5 w-3.5 text-muted-foreground" />
                  </div>
                )}
              </div>
            ))}

            {loading && (
              <div className="flex gap-2 justify-start">
                <div className="shrink-0 w-7 h-7 rounded-full bg-gradient-to-br from-teal-500/20 to-blue-500/20 flex items-center justify-center">
                  <Bot className="h-3.5 w-3.5 text-teal-400" />
                </div>
                <div className="bg-muted/50 border border-border/30 rounded-2xl rounded-bl-md px-4 py-3">
                  <Loader2 className="h-4 w-4 text-teal-400 animate-spin" />
                </div>
              </div>
            )}
          </div>

          {/* Quick suggestions */}
          {messages.length <= 2 && suggestions.length > 0 && (
            <div className="px-4 pb-2 flex flex-wrap gap-1.5">
              {suggestions.slice(0, 4).map((s) => (
                <button
                  key={s}
                  onClick={() => sendMessage(s)}
                  className="text-[11px] px-2.5 py-1 rounded-full border border-teal-500/20 bg-teal-500/5 text-teal-400 hover:bg-teal-500/15 transition-colors"
                >
                  {s}
                </button>
              ))}
            </div>
          )}

          {/* Escalate bar */}
          {messages.length >= 4 && sessionId && (
            <div className="px-4 pb-2">
              <button
                onClick={handleEscalate}
                disabled={loading}
                className="w-full flex items-center justify-center gap-1.5 text-[11px] py-1.5 rounded-lg border border-amber-500/20 bg-amber-500/5 text-amber-400 hover:bg-amber-500/15 transition-colors"
              >
                <AlertTriangle className="h-3 w-3" />
                Escalate to Human Agent
              </button>
            </div>
          )}

          {/* Input */}
          <div className="px-3 py-3 border-t border-border/40">
            <div className="flex items-center gap-2 bg-muted/30 rounded-xl px-3 py-1.5 border border-border/30 focus-within:border-teal-500/40 transition-colors">
              <input
                ref={inputRef}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={handleKeyDown}
                placeholder="Type a message..."
                disabled={loading}
                className="flex-1 bg-transparent text-sm text-foreground placeholder:text-muted-foreground outline-none"
              />
              <button
                onClick={() => sendMessage(input)}
                disabled={!input.trim() || loading}
                className="p-1.5 rounded-lg text-teal-400 hover:bg-teal-500/15 disabled:opacity-30 disabled:hover:bg-transparent transition-colors"
              >
                <Send className="h-4 w-4" />
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
