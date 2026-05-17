"use client";

import { WifiOff } from "lucide-react";
import { useSocketContext } from "@/contexts/SocketContext";

export default function ConnectionBanner() {
  const { connected } = useSocketContext();

  if (connected) return null;

  return (
    <div className="sticky top-0 z-40 flex items-center justify-center gap-2 px-4 py-2 bg-amber-500/15 border-b border-amber-500/25 text-amber-300 text-xs font-medium animate-pulse">
      <WifiOff className="h-3.5 w-3.5" />
      Connection lost — attempting to reconnect...
    </div>
  );
}
