"use client";

import { useCallback, useRef, useState } from "react";
import Link from "next/link";
import { apiFetch } from "@/lib/utils";
import type { CopilotChatTurn, ExecutiveCopilotResponse } from "@/lib/copilot-types";
import CopilotStructuredResponse from "@/components/copilot/CopilotStructuredResponse";
import {
  buildCopilotBriefingExport,
  downloadTextFile,
  openPrintableBriefing,
} from "@/lib/export-operational-summary";
import {
  ArrowLeft,
  ChevronRight,
  Download,
  FileText,
  Loader2,
  Printer,
  Send,
  Sparkles,
} from "lucide-react";

function id() {
  return `${Date.now()}-${Math.random().toString(36).slice(2, 9)}`;
}

const PROMPTS = [
  "Why is operational risk increasing?",
  "Which telecom cluster is most unstable?",
  "What is causing QoS degradation?",
  "How many subscribers are currently at risk?",
  "What is the projected business impact?",
  "Which incidents need immediate executive attention?",
  "What recovery strategy has the highest stabilization probability?",
];

export default function ExecutiveCopilotPage() {
  const [turns, setTurns] = useState<CopilotChatTurn[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  const scrollDown = () => {
    requestAnimationFrame(() => bottomRef.current?.scrollIntoView({ behavior: "smooth" }));
  };

  const send = useCallback(
    async (message: string, briefing = false) => {
      const trimmed = message.trim();
      if (!briefing && !trimmed) return;
      setError(null);
      setLoading(true);
      if (!briefing) {
        setTurns((t) => [...t, { id: id(), role: "user", userText: trimmed }]);
      }
      scrollDown();
      try {
        const res = await apiFetch<ExecutiveCopilotResponse>("/api/command-center/copilot", {
          method: "POST",
          body: JSON.stringify({ message: briefing ? "Generate executive briefing" : trimmed, briefing }),
        });
        setTurns((t) => [
          ...t,
          {
            id: id(),
            role: "assistant",
            userText: briefing ? "Generate executive briefing" : undefined,
            payload: res.data,
          },
        ]);
        scrollDown();
      } catch (e) {
        setError(e instanceof Error ? e.message : "Request failed");
      } finally {
        setLoading(false);
        setInput("");
      }
    },
    []
  );

  const lastBriefing = [...turns].reverse().find((t) => t.role === "assistant" && t.payload)?.payload;

  return (
    <div className="max-w-[920px] mx-auto pb-12 px-4 md:px-6 space-y-8">
      <div className="flex flex-wrap items-center gap-3 pt-2">
        <Link
          href="/command-center"
          className="inline-flex items-center gap-1 text-[12px] text-muted-foreground hover:text-teal-400 transition-colors"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Command Center
        </Link>
      </div>

      <header className="relative overflow-hidden rounded-2xl border border-violet-500/20 bg-gradient-to-br from-violet-500/10 via-card/80 to-teal-500/5 p-6 md:p-7">
        <div className="absolute -right-20 -top-20 h-56 w-56 rounded-full bg-violet-500/10 blur-3xl pointer-events-none" />
        <div className="relative flex flex-col md:flex-row md:items-start md:justify-between gap-4">
          <div className="flex gap-4">
            <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl border border-violet-500/35 bg-violet-500/10">
              <Sparkles className="h-6 w-6 text-violet-400" strokeWidth={1.5} />
            </div>
            <div>
              <h1 className="text-xl md:text-2xl font-bold tracking-tight">Executive AI Copilot</h1>
              <p className="mt-1.5 text-sm text-muted-foreground leading-relaxed max-w-xl">
                Strategic operations advisor grounded in live incidents, predictive intelligence, multi-agent
                orchestration, and business impact models — not a generic chatbot.
              </p>
            </div>
          </div>
          <div className="flex flex-col sm:items-end gap-2 shrink-0">
            <button
              type="button"
              onClick={() => void send("", true)}
              disabled={loading}
              className="inline-flex items-center justify-center gap-2 rounded-xl border border-amber-500/35 bg-amber-500/10 px-4 py-2.5 text-sm font-semibold text-amber-200/95 hover:bg-amber-500/15 disabled:opacity-50 transition-colors"
            >
              <FileText className="h-4 w-4" />
              Generate executive briefing
            </button>
            {lastBriefing ? (
              <div className="flex flex-wrap gap-3 justify-end text-[11px]">
                <button
                  type="button"
                  onClick={() =>
                    downloadTextFile(
                      `telcortex-copilot-briefing-${Date.now()}.txt`,
                      buildCopilotBriefingExport(lastBriefing)
                    )
                  }
                  className="inline-flex items-center gap-1 text-muted-foreground hover:text-teal-400 transition-colors"
                >
                  <Download className="h-3.5 w-3.5" />
                  Export briefing (.txt)
                </button>
                <button
                  type="button"
                  onClick={() =>
                    openPrintableBriefing(
                      "TelCortex AI — Executive Copilot briefing",
                      buildCopilotBriefingExport(lastBriefing)
                    )
                  }
                  className="inline-flex items-center gap-1 text-muted-foreground hover:text-teal-400 transition-colors"
                >
                  <Printer className="h-3.5 w-3.5" />
                  Print / Save PDF
                </button>
              </div>
            ) : null}
          </div>
        </div>
      </header>

      <section className="rounded-xl border border-border/50 bg-card/20 p-4">
        <p className="text-[10px] font-bold uppercase tracking-wide text-muted-foreground mb-2">
          Executive insight prompts
        </p>
        <div className="flex flex-wrap gap-2">
          {PROMPTS.map((p) => (
            <button
              key={p}
              type="button"
              disabled={loading}
              onClick={() => void send(p, false)}
              className="text-left text-[11px] rounded-lg border border-border/50 bg-background/40 px-2.5 py-1.5 text-foreground/85 hover:border-teal-500/30 hover:bg-teal-500/5 disabled:opacity-50 transition-colors max-w-full"
            >
              {p}
            </button>
          ))}
        </div>
      </section>

      {error && (
        <div className="rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-300">{error}</div>
      )}

      <div className="space-y-6 min-h-[200px]">
        {turns.length === 0 && !loading && (
          <p className="text-sm text-muted-foreground text-center py-12 border border-dashed border-border/40 rounded-xl">
            Ask a question or generate a boardroom-ready briefing. Responses synthesize your live TelCortex
            intelligence stack.
          </p>
        )}
        {turns.map((turn) => (
          <div key={turn.id} className="space-y-2">
            {turn.role === "user" && turn.userText && (
              <div className="flex justify-end">
                <div className="max-w-[85%] rounded-2xl rounded-tr-md border border-border/50 bg-muted/25 px-4 py-2.5 text-[13px] text-foreground/95">
                  {turn.userText}
                </div>
              </div>
            )}
            {turn.role === "assistant" && turn.payload && (
              <div className="space-y-3">
                {turn.payload.query_intent === "executive_briefing" && (
                  <p className="text-[10px] uppercase font-bold text-amber-400/90 tracking-wide">
                    Executive briefing mode
                  </p>
                )}
                {turn.payload.boardroom_header && (
                  <p className="text-[12px] font-semibold text-muted-foreground">{turn.payload.boardroom_header}</p>
                )}
                <CopilotStructuredResponse data={turn.payload} />
                {turn.payload.follow_up_suggestions?.length > 0 && (
                  <div className="pt-2 border-t border-border/35">
                    <p className="text-[10px] font-bold uppercase text-muted-foreground mb-2">Suggested follow-up</p>
                    <div className="flex flex-wrap gap-2">
                      {turn.payload.follow_up_suggestions.map((s) => (
                        <button
                          key={s}
                          type="button"
                          disabled={loading}
                          onClick={() => void send(s, false)}
                          className="inline-flex items-center gap-1 text-[11px] rounded-lg border border-violet-500/20 bg-violet-500/5 px-2.5 py-1.5 text-violet-200/90 hover:bg-violet-500/10 disabled:opacity-50 transition-colors"
                        >
                          {s}
                          <ChevronRight className="h-3 w-3 opacity-60" />
                        </button>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        ))}
        {loading && (
          <div className="flex items-center gap-2 text-muted-foreground text-sm py-4">
            <Loader2 className="h-4 w-4 animate-spin text-teal-400" />
            Synthesizing from Command Center state…
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      <form
        className="sticky bottom-0 pt-2 pb-4 bg-gradient-to-t from-background via-background to-transparent"
        onSubmit={(e) => {
          e.preventDefault();
          void send(input, false);
        }}
      >
        <div className="flex gap-2 rounded-2xl border border-border/50 bg-card/40 p-2 shadow-lg">
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask the copilot about risk, clusters, QoS, subscribers, impact, or recovery…"
            className="flex-1 min-w-0 bg-transparent border-0 px-3 py-2 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-0"
            disabled={loading}
            maxLength={2000}
          />
          <button
            type="submit"
            disabled={loading || !input.trim()}
            className="shrink-0 inline-flex items-center gap-2 rounded-xl bg-teal-600/90 hover:bg-teal-600 text-white px-4 py-2 text-sm font-semibold disabled:opacity-40 transition-colors"
          >
            <Send className="h-4 w-4" />
            Send
          </button>
        </div>
      </form>
    </div>
  );
}
