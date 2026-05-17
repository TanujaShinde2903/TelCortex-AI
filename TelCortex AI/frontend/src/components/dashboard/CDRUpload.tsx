"use client";

import { useState, useRef } from "react";
import { Database, Loader2, FileUp, Zap, Trash2, Info, Radio, Square } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import { toast } from "sonner";
import { API_URL } from "@/lib/utils";
import type { BatchEvent, StreamState } from "@/hooks/useSocket";

interface CDRUploadProps {
  batchProgress: BatchEvent | null;
  streamState: StreamState;
  onDataGenerated: () => void;
}


export default function CDRUpload({ batchProgress, streamState, onDataGenerated }: CDRUploadProps) {
  const [uploading, setUploading] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [resetting, setResetting] = useState(false);
  const [streamLoading, setStreamLoading] = useState(false);
  const [showFormat, setShowFormat] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  const handleUpload = async (file: File) => {
    setUploading(true);
    const form = new FormData();
    form.append("file", file);
    try {
      const res = await fetch(`${API_URL}/api/cdr/upload`, { method: "POST", body: form });
      const data = await res.json();
      if (res.ok) { toast.success(data.message); onDataGenerated(); }
      else { toast.error(data.message || "Upload failed"); }
    } catch { toast.error("Upload failed — check API connection"); }
    finally { setUploading(false); }
  };

  const handleGenerate = async () => {
    setGenerating(true);
    try {
      const res = await fetch(`${API_URL}/api/cdr/demo`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ num_records: 150 }),
      });
      const data = await res.json();
      if (res.ok) { toast.success(data.message); onDataGenerated(); }
      else { toast.error(data.message || "Generation failed"); }
    } catch { toast.error("Generation failed — check API connection"); }
    finally { setGenerating(false); }
  };

  const handleReset = async () => {
    if (!confirm("This will delete ALL data (records, analyses, alerts). Continue?")) return;
    setResetting(true);
    try {
      const res = await fetch(`${API_URL}/api/cdr/reset`, { method: "POST" });
      const data = await res.json();
      if (res.ok) { toast.success("All data cleared"); onDataGenerated(); }
      else { toast.error(data.message || "Reset failed"); }
    } catch { toast.error("Reset failed — check API connection"); }
    finally { setResetting(false); }
  };

  const handleStreamToggle = async () => {
    setStreamLoading(true);
    const endpoint = streamState.running ? "stop" : "start";
    try {
      const res = await fetch(`${API_URL}/api/cdr/stream/${endpoint}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ rate: 1 }),
      });
      const data = await res.json();
      if (res.ok) {
        toast.success(data.message);
        if (endpoint === "start") onDataGenerated();
      } else {
        toast.error(data.message || `Stream ${endpoint} failed`);
      }
    } catch { toast.error("Stream control failed — check API connection"); }
    finally { setStreamLoading(false); }
  };

  const progress = batchProgress?.progress_pct || 0;
  const isProcessing = batchProgress?.type === "batch_started" || batchProgress?.type === "batch_progress";
  const busy = generating || uploading || resetting;

  return (
    <Card className="glass">
      <CardHeader className="pb-3">
        <div className="flex items-center justify-between">
          <CardTitle className="text-sm font-medium flex items-center gap-2">
            <Database className="h-4 w-4 text-teal-400" />
            Data Ingestion
          </CardTitle>
          <button onClick={() => setShowFormat(!showFormat)} className="text-muted-foreground hover:text-foreground transition-colors">
            <Info className="h-3.5 w-3.5" />
          </button>
        </div>
      </CardHeader>
      <CardContent className="space-y-3">
        <div className="grid grid-cols-2 gap-2">
          <Button variant="glow" size="sm" className="w-full gap-1.5 text-xs" onClick={() => handleGenerate()} disabled={busy}>
            {generating ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Zap className="h-3.5 w-3.5" />}
            Demo Data
          </Button>
          <Button variant="outline" size="sm" className="w-full gap-1.5 text-xs" onClick={() => fileRef.current?.click()} disabled={busy}>
            {uploading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <FileUp className="h-3.5 w-3.5" />}
            Upload CSV
          </Button>
        </div>

        <Button
          size="sm"
          className={`w-full gap-1.5 text-xs transition-all ${
            streamState.running
              ? "bg-red-500/15 text-red-400 hover:bg-red-500/25 border border-red-500/30"
              : "bg-emerald-500/15 text-emerald-400 hover:bg-emerald-500/25 border border-emerald-500/30"
          }`}
          variant="ghost"
          onClick={handleStreamToggle}
          disabled={streamLoading}
        >
          {streamLoading ? (
            <Loader2 className="h-3.5 w-3.5 animate-spin" />
          ) : streamState.running ? (
            <Square className="h-3.5 w-3.5" />
          ) : (
            <Radio className="h-3.5 w-3.5" />
          )}
          {streamState.running ? "Stop Live Stream" : "Start Live Stream"}
        </Button>

        {streamState.running && (
          <div className="flex items-center gap-2 rounded-lg bg-emerald-500/10 border border-emerald-500/20 px-3 py-2">
            <span className="relative flex h-2 w-2">
              <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75" />
              <span className="relative inline-flex rounded-full h-2 w-2 bg-emerald-400" />
            </span>
            <div className="flex-1 min-w-0">
              <p className="text-[11px] font-medium text-emerald-400">Streaming live</p>
              <p className="text-[10px] text-muted-foreground">
                {streamState.records_generated.toLocaleString()} records at ~{streamState.rate} CDR/s
              </p>
            </div>
          </div>
        )}

        <Button
          variant="ghost"
          size="sm"
          className="w-full gap-1.5 text-xs text-red-400 hover:text-red-300 hover:bg-red-500/10"
          onClick={handleReset}
          disabled={busy}
        >
          {resetting ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Trash2 className="h-3.5 w-3.5" />}
          Reset All Data
        </Button>

        <input ref={fileRef} type="file" accept=".csv" className="hidden" onChange={(e) => { const f = e.target.files?.[0]; if (f) handleUpload(f); e.target.value = ""; }} />

        {isProcessing && (
          <div className="space-y-2">
            <div className="flex items-center justify-between text-xs">
              <span className="text-muted-foreground flex items-center gap-1">
                <Loader2 className="h-3 w-3 animate-spin" /> Processing...
              </span>
              <span className="font-medium text-primary">{progress.toFixed(0)}%</span>
            </div>
            <Progress value={progress} className="h-1.5" />
            {batchProgress?.processed !== undefined && (
              <p className="text-[10px] text-muted-foreground text-center">
                {batchProgress.processed} / {batchProgress.total} records
              </p>
            )}
          </div>
        )}

        {batchProgress?.type === "batch_completed" && (
          <p className="text-xs text-emerald-400 font-medium text-center py-1">
            Batch complete — {batchProgress.processed}/{batchProgress.total} processed
          </p>
        )}

        {showFormat && (
          <div className="rounded-lg bg-muted/50 p-3 text-[10px] text-muted-foreground space-y-1.5 border border-border/30">
            <p className="font-semibold text-foreground text-[11px]">CSV Column Format:</p>
            <p><strong className="text-foreground">Required:</strong> caller_number, callee_number</p>
            <p><strong className="text-foreground">Recommended:</strong> call_type (voice/sms/data), duration_seconds, start_time (ISO), cell_tower_id, signal_strength (dBm), call_quality_score (0-5), billing_amount, is_international (true/false), status (completed/dropped/failed)</p>
            <p><strong className="text-foreground">Optional:</strong> end_time, data_usage_mb, imsi, imei</p>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
