"use client";

import { useState, useRef, useEffect, useCallback } from "react";
import { Send, Bot, User, Sparkles, Cpu, Copy, Check, MessageSquarePlus, Trash2 } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Badge } from "@/components/ui/badge";
import { API_URL } from "@/lib/utils";
import ReactMarkdown from "react-markdown";

interface Message {
  role: "user" | "assistant";
  content: string;
  data?: Record<string, unknown>;
  type?: string;
  engine?: "llm" | "rule_based";
  suggestedFollowups?: string[];
  timestamp: string;
}

const STORAGE_KEY = "TelCortex_chat_history";

const EXAMPLE_QUESTIONS = [
  { q: "What happened on tower TWR-003 today?", icon: "📡" },
  { q: "Show me a fraud detection summary", icon: "🛡️" },
  { q: "Which towers have the worst drop rates?", icon: "📉" },
  { q: "Are there any churn risks?", icon: "👤" },
  { q: "What's the overall SLA compliance?", icon: "📊" },
  { q: "Show me recent critical alerts", icon: "🚨" },
  { q: "Average risk score breakdown", icon: "📈" },
  { q: "Any correlations between agents?", icon: "🔗" },
];

function InlineDataTable({ data }: { data: unknown }) {
  if (!data || typeof data !== "object") return null;
  if (Array.isArray(data) && data.length > 0 && typeof data[0] === "object") {
    const items = data.slice(0, 10);
    const keys = Object.keys(items[0] as Record<string, unknown>).slice(0, 6);
    return (
      <div className="mt-2 overflow-x-auto rounded-lg border border-border/30">
        <table className="w-full text-[10px]">
          <thead>
            <tr className="border-b border-border/30 bg-muted/20">
              {keys.map((k) => (
                <th key={k} className="px-2 py-1.5 text-left font-semibold text-muted-foreground uppercase">{k}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {items.map((row, i) => (
              <tr key={i} className="border-b border-border/10">
                {keys.map((k) => (
                  <td key={k} className="px-2 py-1">{String((row as Record<string, unknown>)[k] ?? "—")}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
        {data.length > 10 && (
          <p className="text-[9px] text-muted-foreground px-2 py-1">Showing 10 of {data.length} rows</p>
        )}
      </div>
    );
  }
  return null;
}

function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  const handleCopy = () => {
    navigator.clipboard.writeText(text).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    });
  };
  return (
    <button
      onClick={handleCopy}
      className="p-1 rounded text-muted-foreground hover:text-foreground hover:bg-muted/40 transition-colors"
      title="Copy answer"
    >
      {copied ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
    </button>
  );
}

export default function QueryPanel({ fullScreen }: { fullScreen?: boolean }) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  // Load from localStorage
  useEffect(() => {
    if (fullScreen) {
      try {
        const stored = localStorage.getItem(STORAGE_KEY);
        if (stored) setMessages(JSON.parse(stored));
      } catch { /* ignore */ }
    }
  }, [fullScreen]);

  // Persist to localStorage
  useEffect(() => {
    if (fullScreen && messages.length > 0) {
      try {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(messages.slice(-100)));
      } catch { /* ignore */ }
    }
  }, [messages, fullScreen]);

  useEffect(() => {
    scrollRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  // Auto-resize textarea
  useEffect(() => {
    if (textareaRef.current) {
      textareaRef.current.style.height = "auto";
      textareaRef.current.style.height = Math.min(textareaRef.current.scrollHeight, 120) + "px";
    }
  }, [input]);

  const sendQuery = useCallback(async (question: string) => {
    if (!question.trim()) return;
    const userMsg: Message = { role: "user", content: question, timestamp: new Date().toISOString() };
    setMessages((prev) => [...prev, userMsg]);
    setInput("");
    setLoading(true);

    try {
      const res = await fetch(`${API_URL}/api/query/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question }),
      });
      const json = await res.json();
      if (res.ok && json.data) {
        setMessages((prev) => [...prev, {
          role: "assistant",
          content: json.data.answer || "Analysis complete.",
          data: json.data.data,
          type: json.data.type,
          engine: json.data.engine || "rule_based",
          suggestedFollowups: json.data.suggested_followups || [],
          timestamp: new Date().toISOString(),
        }]);
      } else {
        setMessages((prev) => [...prev, { role: "assistant", content: json.message || "Could not process that.", timestamp: new Date().toISOString() }]);
      }
    } catch {
      setMessages((prev) => [...prev, { role: "assistant", content: "Connection error — is the backend running?", timestamp: new Date().toISOString() }]);
    } finally {
      setLoading(false);
    }
  }, []);

  const clearChat = () => {
    setMessages([]);
    if (fullScreen) localStorage.removeItem(STORAGE_KEY);
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      sendQuery(input);
    }
  };

  /* ─── Full-screen premium chat ─── */
  if (fullScreen) {
    return (
      <div className="flex flex-col h-full">
        {/* Header */}
        <div className="flex items-center justify-between px-4 py-3 border-b border-border/30">
          <div className="flex items-center gap-2">
            <div className="p-1.5 rounded-lg bg-gradient-to-br from-teal-500/20 to-blue-500/20 border border-teal-500/30">
              <Bot className="h-4 w-4 text-teal-400" />
            </div>
            <div>
              <h2 className="text-sm font-semibold">TelCortex AI</h2>
              <p className="text-[10px] text-muted-foreground">Ask anything about your telecom data</p>
            </div>
          </div>
          <div className="flex items-center gap-1">
            {messages.length > 0 && (
              <>
                <button onClick={clearChat} className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-[11px] text-muted-foreground hover:text-foreground hover:bg-muted/40 transition-colors" title="New conversation">
                  <MessageSquarePlus className="h-3.5 w-3.5" />
                  New Chat
                </button>
                <button onClick={clearChat} className="p-1.5 rounded-lg text-muted-foreground hover:text-red-400 hover:bg-red-500/10 transition-colors" title="Clear history">
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </>
            )}
          </div>
        </div>

        {/* Messages */}
        <div className="flex-1 overflow-auto">
          <div className="max-w-[800px] mx-auto px-4 py-4">
            {messages.length === 0 && (
              <div className="flex flex-col items-center justify-center py-16">
                <div className="w-16 h-16 mb-4 rounded-2xl bg-gradient-to-br from-teal-500/20 to-blue-500/20 flex items-center justify-center border border-teal-500/20">
                  <Bot className="h-8 w-8 text-teal-400" />
                </div>
                <h3 className="text-lg font-semibold mb-1">How can I help?</h3>
                <p className="text-sm text-muted-foreground mb-8">Ask me anything about your telecom data</p>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 w-full max-w-[600px]">
                  {EXAMPLE_QUESTIONS.map(({ q, icon }) => (
                    <button
                      key={q}
                      onClick={() => sendQuery(q)}
                      className="flex items-center gap-3 px-4 py-3 rounded-xl border border-border/40 bg-card/50 hover:bg-muted/40 hover:border-primary/30 transition-all text-left group"
                    >
                      <span className="text-base">{icon}</span>
                      <span className="text-xs text-muted-foreground group-hover:text-foreground transition-colors">{q}</span>
                    </button>
                  ))}
                </div>
              </div>
            )}

            <div className="space-y-4">
              {messages.map((msg, i) => (
                <div key={i}>
                  <div className={`flex gap-3 ${msg.role === "user" ? "justify-end" : ""}`}>
                    {msg.role === "assistant" && (
                      <div className="shrink-0 w-7 h-7 rounded-lg bg-gradient-to-br from-teal-500/20 to-blue-500/20 flex items-center justify-center mt-0.5">
                        <Bot className="h-4 w-4 text-teal-400" />
                      </div>
                    )}
                    <div className={`max-w-full md:max-w-[80%] rounded-2xl px-4 py-3 ${
                      msg.role === "user"
                        ? "bg-gradient-to-r from-teal-600 to-teal-700 text-white"
                        : "bg-muted/40 text-foreground border border-border/20"
                    }`}>
                      {msg.role === "assistant" ? (
                        <div className="prose-sm text-xs leading-relaxed [&_p]:mb-2 [&_ul]:mb-2 [&_ol]:mb-2 [&_li]:mb-0.5 [&_strong]:font-semibold [&_h1]:text-sm [&_h2]:text-xs [&_h3]:text-xs [&_code]:bg-muted/60 [&_code]:px-1 [&_code]:py-0.5 [&_code]:rounded [&_code]:text-[10px]">
                          <ReactMarkdown>{msg.content}</ReactMarkdown>
                        </div>
                      ) : (
                        <p className="whitespace-pre-wrap text-xs leading-relaxed">{msg.content}</p>
                      )}

                      {msg.role === "assistant" && (
                        <div className="flex items-center gap-1.5 mt-2 flex-wrap">
                          {msg.type && <Badge variant="secondary" className="text-[9px]">{msg.type}</Badge>}
                          {msg.engine && (
                            <Badge variant="outline" className={`text-[9px] gap-0.5 ${
                              msg.engine === "llm" ? "border-purple-500/40 text-purple-400" : "border-zinc-500/40 text-zinc-400"
                            }`}>
                              {msg.engine === "llm" ? <><Sparkles className="h-2.5 w-2.5" /> AI</> : <><Cpu className="h-2.5 w-2.5" /> Rules</>}
                            </Badge>
                          )}
                          <CopyButton text={msg.content} />
                        </div>
                      )}

                      {msg.data && <InlineDataTable data={msg.data} />}

                      {msg.data && !Array.isArray(msg.data) && (
                        <details className="mt-2">
                          <summary className="text-[10px] text-muted-foreground cursor-pointer hover:text-foreground">
                            View raw data
                          </summary>
                          <pre className="text-[9px] mt-1 p-2 rounded-lg bg-background/60 overflow-x-auto max-h-32 border border-border/20">
                            {JSON.stringify(msg.data, null, 2)}
                          </pre>
                        </details>
                      )}
                    </div>
                    {msg.role === "user" && (
                      <div className="shrink-0 w-7 h-7 rounded-lg bg-teal-600/30 flex items-center justify-center mt-0.5">
                        <User className="h-4 w-4 text-teal-300" />
                      </div>
                    )}
                  </div>

                  {msg.role === "assistant" && msg.suggestedFollowups && msg.suggestedFollowups.length > 0 && (
                    <div className="ml-10 mt-2 flex flex-wrap gap-1.5">
                      {msg.suggestedFollowups.map((q, fi) => (
                        <button
                          key={fi}
                          onClick={() => sendQuery(q)}
                          disabled={loading}
                          className="text-[10px] px-2.5 py-1 rounded-full border border-purple-500/20 text-muted-foreground hover:text-purple-400 hover:border-purple-500/40 hover:bg-purple-500/5 transition-all disabled:opacity-50"
                        >
                          {q}
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              ))}

              {loading && (
                <div className="flex gap-3">
                  <div className="shrink-0 w-7 h-7 rounded-lg bg-gradient-to-br from-teal-500/20 to-blue-500/20 flex items-center justify-center">
                    <Bot className="h-4 w-4 text-teal-400" />
                  </div>
                  <div className="bg-muted/40 rounded-2xl px-4 py-3 border border-border/20">
                    <div className="flex items-center gap-1.5">
                      <span className="w-1.5 h-1.5 bg-teal-400 rounded-full animate-bounce" style={{ animationDelay: "0ms" }} />
                      <span className="w-1.5 h-1.5 bg-teal-400 rounded-full animate-bounce" style={{ animationDelay: "150ms" }} />
                      <span className="w-1.5 h-1.5 bg-teal-400 rounded-full animate-bounce" style={{ animationDelay: "300ms" }} />
                    </div>
                  </div>
                </div>
              )}
              <div ref={scrollRef} />
            </div>
          </div>
        </div>

        {/* Input bar */}
        <div className="border-t border-border/30 px-4 py-3">
          <div className="max-w-[800px] mx-auto flex gap-2 items-end">
            <div className="flex-1 relative">
              <textarea
                ref={textareaRef}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={handleKeyDown}
                placeholder="Ask anything about your telecom data..."
                rows={1}
                disabled={loading}
                className="w-full resize-none px-4 py-2.5 text-sm rounded-xl border border-border/50 bg-muted/30 text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary/40 focus:border-primary/40 disabled:opacity-50 transition-all"
              />
            </div>
            <Button
              size="icon"
              onClick={() => sendQuery(input)}
              disabled={loading || !input.trim()}
              className="rounded-xl h-10 w-10 shrink-0"
            >
              <Send className="h-4 w-4" />
            </Button>
          </div>
          <p className="text-[9px] text-muted-foreground text-center mt-1.5 max-w-[800px] mx-auto">
            Shift+Enter for new line · Chat history saved locally
          </p>
        </div>
      </div>
    );
  }

  /* ─── Compact card version for dashboard ─── */
  return (
    <Card className="glass flex flex-col h-full">
      <CardHeader className="pb-3">
        <div className="flex items-center justify-between">
          <CardTitle className="text-sm font-medium flex items-center gap-2">
            <div className="p-1 rounded-md bg-teal-500/15">
              <Bot className="h-3.5 w-3.5 text-teal-400" />
            </div>
            TelCortex
          </CardTitle>
          {messages.length > 0 && (
            <button onClick={clearChat} className="text-[10px] text-muted-foreground hover:text-foreground transition-colors">
              Clear
            </button>
          )}
        </div>
      </CardHeader>

      <CardContent className="flex-1 flex flex-col min-h-0">
        <ScrollArea className="flex-1 mb-3 h-72">
          <div className="space-y-3 pr-3">
            {messages.length === 0 && (
              <div className="text-center py-4">
                <div className="w-12 h-12 mx-auto mb-3 rounded-2xl bg-gradient-to-br from-teal-500/20 to-blue-500/20 flex items-center justify-center border border-teal-500/20">
                  <Bot className="h-6 w-6 text-teal-400" />
                </div>
                <p className="text-sm font-medium text-foreground mb-1">Hey, I&apos;m TelCortex</p>
                <p className="text-xs text-muted-foreground mb-4">Ask me anything about your telecom data</p>
                <div className="flex flex-wrap gap-1.5 justify-center">
                  {EXAMPLE_QUESTIONS.slice(0, 4).map(({ q }) => (
                    <button
                      key={q}
                      onClick={() => sendQuery(q)}
                      className="text-[10px] px-2.5 py-1 rounded-full border border-teal-500/20 text-muted-foreground hover:text-teal-400 hover:border-teal-500/40 hover:bg-teal-500/5 transition-all"
                    >
                      {q}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {messages.map((msg, i) => (
              <div key={i}>
                <div className={`flex gap-2 ${msg.role === "user" ? "justify-end" : ""}`}>
                  {msg.role === "assistant" && (
                    <div className="shrink-0 w-6 h-6 rounded-lg bg-gradient-to-br from-teal-500/20 to-blue-500/20 flex items-center justify-center">
                      <Bot className="h-3.5 w-3.5 text-teal-400" />
                    </div>
                  )}
                  <div className={`max-w-full md:max-w-[85%] rounded-xl px-3 py-2 text-sm ${
                    msg.role === "user"
                      ? "bg-gradient-to-r from-teal-600 to-teal-700 text-white"
                      : "bg-muted/60 text-foreground border border-border/30"
                  }`}>
                    <p className="whitespace-pre-wrap text-xs leading-relaxed">{msg.content}</p>
                    {msg.role === "assistant" && (
                      <div className="flex items-center gap-1.5 mt-1.5 flex-wrap">
                        {msg.type && <Badge variant="secondary" className="text-[9px]">{msg.type}</Badge>}
                        {msg.engine && (
                          <Badge variant="outline" className={`text-[9px] gap-0.5 ${
                            msg.engine === "llm" ? "border-purple-500/40 text-purple-400" : "border-zinc-500/40 text-zinc-400"
                          }`}>
                            {msg.engine === "llm" ? <><Sparkles className="h-2.5 w-2.5" /> AI</> : <><Cpu className="h-2.5 w-2.5" /> Rules</>}
                          </Badge>
                        )}
                      </div>
                    )}
                  </div>
                  {msg.role === "user" && (
                    <div className="shrink-0 w-6 h-6 rounded-lg bg-teal-600/30 flex items-center justify-center">
                      <User className="h-3.5 w-3.5 text-teal-300" />
                    </div>
                  )}
                </div>
              </div>
            ))}

            {loading && (
              <div className="flex gap-2">
                <div className="shrink-0 w-6 h-6 rounded-lg bg-gradient-to-br from-teal-500/20 to-blue-500/20 flex items-center justify-center">
                  <Bot className="h-3.5 w-3.5 text-teal-400" />
                </div>
                <div className="bg-muted/60 rounded-xl px-3 py-2 border border-border/30">
                  <div className="flex items-center gap-1.5">
                    <span className="w-1.5 h-1.5 bg-teal-400 rounded-full animate-bounce" style={{ animationDelay: "0ms" }} />
                    <span className="w-1.5 h-1.5 bg-teal-400 rounded-full animate-bounce" style={{ animationDelay: "150ms" }} />
                    <span className="w-1.5 h-1.5 bg-teal-400 rounded-full animate-bounce" style={{ animationDelay: "300ms" }} />
                  </div>
                </div>
              </div>
            )}
            <div ref={scrollRef} />
          </div>
        </ScrollArea>

        <div className="flex gap-2">
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && !e.shiftKey && sendQuery(input)}
            placeholder="Ask anything about your telecom data..."
            className="flex-1 h-9 px-3 text-xs rounded-xl border border-border/50 bg-muted/30 text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-1 focus:ring-primary/40"
            disabled={loading}
          />
          <Button size="icon" onClick={() => sendQuery(input)} disabled={loading || !input.trim()} className="rounded-xl h-9 w-9">
            <Send className="h-4 w-4" />
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}
