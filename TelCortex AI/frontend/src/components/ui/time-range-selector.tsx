"use client";

import { useState } from "react";
import { Calendar } from "lucide-react";

interface TimeRange {
  hours: number | null;
  label: string;
}

const PRESETS: TimeRange[] = [
  { hours: 1, label: "1h" },
  { hours: 6, label: "6h" },
  { hours: 24, label: "24h" },
  { hours: 168, label: "7d" },
  { hours: 720, label: "30d" },
  { hours: null, label: "All" },
];

interface TimeRangeSelectorProps {
  value: number | null;
  onChange: (hours: number | null) => void;
  className?: string;
}

export default function TimeRangeSelector({ value, onChange, className = "" }: TimeRangeSelectorProps) {
  const [showCustom, setShowCustom] = useState(false);
  const [customStart, setCustomStart] = useState("");
  const [customEnd, setCustomEnd] = useState("");

  const handleCustomApply = () => {
    if (!customStart) return;
    const start = new Date(customStart);
    const end = customEnd ? new Date(customEnd) : new Date();
    const diffHours = Math.max(1, Math.ceil((end.getTime() - start.getTime()) / 3600000));
    onChange(diffHours);
    setShowCustom(false);
  };

  return (
    <div className={`flex items-center gap-1 ${className}`}>
      <div className="flex items-center rounded-lg border border-border/40 bg-muted/20 p-0.5">
        {PRESETS.map((preset) => (
          <button
            key={preset.label}
            onClick={() => { onChange(preset.hours); setShowCustom(false); }}
            className={`px-2.5 py-1 text-[11px] font-medium rounded-md transition-all ${
              value === preset.hours && !showCustom
                ? "bg-primary/20 text-primary border border-primary/30 shadow-sm"
                : "text-muted-foreground hover:text-foreground hover:bg-muted/40"
            }`}
          >
            {preset.label}
          </button>
        ))}
        <button
          onClick={() => setShowCustom(!showCustom)}
          className={`px-2 py-1 rounded-md transition-all ${
            showCustom
              ? "bg-primary/20 text-primary border border-primary/30"
              : "text-muted-foreground hover:text-foreground hover:bg-muted/40"
          }`}
          title="Custom range"
        >
          <Calendar className="h-3.5 w-3.5" />
        </button>
      </div>

      {showCustom && (
        <div className="flex items-center gap-1.5 ml-1">
          <input
            type="datetime-local"
            value={customStart}
            onChange={(e) => setCustomStart(e.target.value)}
            className="h-7 px-2 text-[10px] rounded-md border border-border/50 bg-muted/30 text-foreground focus:outline-none focus:ring-1 focus:ring-primary/40 [color-scheme:dark]"
          />
          <span className="text-[10px] text-muted-foreground">to</span>
          <input
            type="datetime-local"
            value={customEnd}
            onChange={(e) => setCustomEnd(e.target.value)}
            className="h-7 px-2 text-[10px] rounded-md border border-border/50 bg-muted/30 text-foreground focus:outline-none focus:ring-1 focus:ring-primary/40 [color-scheme:dark]"
            placeholder="now"
          />
          <button
            onClick={handleCustomApply}
            disabled={!customStart}
            className="h-7 px-2.5 text-[10px] font-medium rounded-md bg-primary/20 text-primary border border-primary/30 hover:bg-primary/30 transition-colors disabled:opacity-40"
          >
            Apply
          </button>
        </div>
      )}
    </div>
  );
}

export type { TimeRange };
