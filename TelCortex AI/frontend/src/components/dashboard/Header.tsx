"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Activity, Bot, Wifi, WifiOff, LogOut, User } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { getUser, clearAuth } from "@/lib/auth";
import { API_URL } from "@/lib/utils";

interface HeaderProps {
  connected: boolean;
  totalRecords: number;
  activeAlerts: number;
}

export default function Header({ connected, totalRecords, activeAlerts }: HeaderProps) {
  const router = useRouter();
  const [user, setUser] = useState<{ username: string; role: string } | null>(null);
  const [authEnabled, setAuthEnabled] = useState(false);

  useEffect(() => {
    const u = getUser();
    if (u) setUser(u);

    fetch(`${API_URL}/api/auth/status`)
      .then((r) => r.json())
      .then((j) => setAuthEnabled(j.data?.auth_enabled ?? false))
      .catch(() => {});
  }, []);

  const handleLogout = () => {
    clearAuth();
    router.push("/login");
  };

  return (
    <header className="glass-bright sticky top-0 z-50 border-b border-primary/10 px-6 py-3">
      <div className="flex items-center justify-between max-w-[1600px] mx-auto">
        <div className="flex items-center gap-3">
          <div className="relative p-2 rounded-xl bg-gradient-to-br from-teal-500/20 to-blue-500/20 border border-teal-500/30">
            <Bot className="h-6 w-6 text-teal-400" />
            <span className="absolute -top-0.5 -right-0.5 flex h-2.5 w-2.5">
              <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-teal-400 opacity-75" />
              <span className="relative inline-flex rounded-full h-2.5 w-2.5 bg-teal-400" />
            </span>
          </div>
          <div>
            <h1 className="text-xl font-bold tracking-tight">
              Tel<span className="gradient-text">Cortex</span> AI
            </h1>
            <p className="text-[10px] text-muted-foreground tracking-wide uppercase">Telecom Intelligence Platform</p>
          </div>
        </div>

        <div className="flex items-center gap-4">
          <div className="hidden sm:flex items-center gap-2 text-sm px-3 py-1.5 rounded-lg bg-muted/50">
            <Activity className="h-3.5 w-3.5 text-muted-foreground" />
            <span className="text-muted-foreground text-xs">{totalRecords.toLocaleString()} records</span>
          </div>

          {activeAlerts > 0 && (
            <Badge variant="critical" className="animate-pulse gap-1">
              <span className="w-1.5 h-1.5 rounded-full bg-red-400 inline-block" />
              {activeAlerts} Alert{activeAlerts !== 1 ? "s" : ""}
            </Badge>
          )}

          <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-muted/50">
            {connected ? (
              <>
                <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
                <Wifi className="h-3.5 w-3.5 text-emerald-400" />
                <span className="text-[10px] text-emerald-400 font-semibold">LIVE</span>
              </>
            ) : (
              <>
                <span className="w-2 h-2 rounded-full bg-red-400" />
                <WifiOff className="h-3.5 w-3.5 text-red-400" />
                <span className="text-[10px] text-red-400 font-semibold">OFF</span>
              </>
            )}
          </div>

          {authEnabled && user && (
            <div className="flex items-center gap-2">
              <div className="hidden sm:flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-muted/50">
                <User className="h-3 w-3 text-teal-400" />
                <span className="text-[10px] text-foreground font-medium">{user.username}</span>
                <Badge variant="outline" className="text-[8px] px-1 py-0">{user.role}</Badge>
              </div>
              <Button
                size="sm"
                variant="ghost"
                className="h-7 w-7 p-0 text-muted-foreground hover:text-red-400"
                onClick={handleLogout}
                title="Logout"
              >
                <LogOut className="h-3.5 w-3.5" />
              </Button>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
