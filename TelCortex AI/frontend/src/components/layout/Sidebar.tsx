"use client";

import { useState, useEffect } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  LayoutDashboard, AlertTriangle, Ticket, Radio, BarChart3, BarChart2,
  Bot, Settings2, ChevronLeft, ChevronRight, Wifi, WifiOff,
  Sun, Moon, Volume2, VolumeX, MessageCircle, Truck, Smartphone,
  BrainCircuit, Sparkles, Mail,
} from "lucide-react";
import { useSocketContext } from "@/contexts/SocketContext";
import { useDashboardContext } from "@/contexts/DashboardContext";
import { useTheme } from "@/contexts/ThemeContext";
import { useOperatorContext } from "@/contexts/OperatorContext";
import { useNotifications } from "@/hooks/useNotifications";
import UserManual from "@/components/layout/UserManual";
import TelcortexLogo from "@/components/branding/TelcortexLogo";

import type { LucideIcon } from "lucide-react";

type NavItem = {
  href: string;
  label: string;
  icon: LucideIcon;
  badgeKey?: "alerts" | "tickets";
};

const NAV_GROUPS: { title: string; items: NavItem[] }[] = [
  {
    title: "Monitor",
    items: [
      { href: "/", label: "Dashboard", icon: LayoutDashboard },
      { href: "/towers", label: "Towers", icon: Radio },
    ],
  },
  {
    title: "Incidents",
    items: [
      { href: "/alerts", label: "Alerts", icon: AlertTriangle, badgeKey: "alerts" },
      { href: "/tickets", label: "Tickets", icon: Ticket, badgeKey: "tickets" },
    ],
  },
  {
    title: "Operations",
    items: [
      { href: "/dispatch", label: "Field Dispatch", icon: Truck },
    ],
  },
  {
    title: "Analytics & AI",
    items: [
      { href: "/analytics", label: "Analytics", icon: BarChart3 },
      { href: "/noc-scorecard", label: "NOC Scorecard", icon: BarChart2 },
      { href: "/command-center", label: "AI Command Center", icon: BrainCircuit },
      { href: "/command-center/copilot", label: "Executive Copilot", icon: Sparkles },
      { href: "/query", label: "TelCortex", icon: Bot },
    ],
  },
  {
    title: "Customer",
    items: [
      { href: "/sim", label: "SIM Management", icon: Smartphone },
      { href: "/chatbot", label: "Customer Chat", icon: MessageCircle },
      { href: "/retention", label: "Retention Campaigns", icon: Mail },
    ],
  },
  {
    title: "System",
    items: [{ href: "/settings", label: "Settings", icon: Settings2 }],
  },
];

const NAV_ITEMS_FLAT = NAV_GROUPS.flatMap((g) => g.items);

const MOBILE_ITEMS = [
  { href: "/", label: "Home", icon: LayoutDashboard },
  { href: "/towers", label: "Towers", icon: Radio },
  { href: "/alerts", label: "Alerts", icon: AlertTriangle, badgeKey: "alerts" as const },
  { href: "/tickets", label: "Tickets", icon: Ticket, badgeKey: "tickets" as const },
  { href: "/settings", label: "More", icon: Settings2 },
];

type ScreenSize = "mobile" | "tablet" | "desktop";

export default function Sidebar({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const { connected } = useSocketContext();
  const { stats, triggerRefresh } = useDashboardContext();
  const { theme, toggleTheme } = useTheme();
  const { soundEnabled, toggleSound } = useNotifications();
  const { operatorId, setOperatorId, operators } = useOperatorContext();

  const handleOperatorChange = (id: string) => {
    setOperatorId(id);
    triggerRefresh();
  };
  const [collapsed, setCollapsed] = useState(false);
  const [screen, setScreen] = useState<ScreenSize>("desktop");
  const [hovered, setHovered] = useState(false);
  const [manualOpen, setManualOpen] = useState(false);

  useEffect(() => {
    const check = () => {
      const w = window.innerWidth;
      if (w < 768) setScreen("mobile");
      else if (w < 1024) { setScreen("tablet"); setCollapsed(true); }
      else setScreen("desktop");
    };
    check();
    window.addEventListener("resize", check);
    return () => window.removeEventListener("resize", check);
  }, []);

  const activeAlerts = stats?.active_alerts ?? 0;
  const openTickets = 0;
  const badges: Record<string, number> = { alerts: activeAlerts, tickets: openTickets };

  const isActive = (href: string) =>
    href === "/" ? pathname === "/" : pathname.startsWith(href);

  const pageTitle = NAV_ITEMS_FLAT.find((i) => isActive(i.href))?.label ?? "Dashboard";
  const sidebarExpanded = screen === "tablet" ? hovered : !collapsed;

  const ThemeIcon = theme === "dark" ? Sun : Moon;
  const SoundIcon = soundEnabled ? Volume2 : VolumeX;

  /* ─── Mobile ─── */
  if (screen === "mobile") {
    return (
      <div className="min-h-screen flex flex-col bg-background">
        <header className="sticky top-0 z-50 glass-bright border-b border-primary/10 px-4 py-2.5 flex items-center justify-between">
          <button
            type="button"
            onClick={() => setManualOpen(true)}
            title="Open user guide"
            className="rounded-lg hover:opacity-80 transition-opacity focus:outline-none focus-visible:ring-2 focus-visible:ring-teal-500/50"
          >
            <TelcortexLogo variant="mobile" />
          </button>
          <div className="flex items-center gap-1.5">
            {operators.length > 0 && (
              <select
                value={operatorId}
                onChange={(e) => handleOperatorChange(e.target.value)}
                className="rounded-md border border-border/30 bg-card/30 px-1.5 py-0.5 text-[9px] font-semibold text-foreground/80 focus:outline-none max-w-[80px] truncate"
                title="Switch operator"
              >
                <option value="default">All</option>
                {operators.map((op) => (
                  <option key={op.id} value={op.id}>{op.name}</option>
                ))}
              </select>
            )}
            <button onClick={toggleTheme} className="p-1.5 rounded-lg text-muted-foreground hover:text-foreground hover:bg-muted/40 transition-colors" title="Toggle theme">
              <ThemeIcon className="h-4 w-4" />
            </button>
            <button onClick={toggleSound} className="p-1.5 rounded-lg text-muted-foreground hover:text-foreground hover:bg-muted/40 transition-colors" title={soundEnabled ? "Mute alerts" : "Unmute alerts"}>
              <SoundIcon className="h-4 w-4" />
            </button>
            {activeAlerts > 0 && (
              <span className="text-[10px] font-semibold text-red-400 bg-red-500/15 px-2 py-0.5 rounded-full">
                {activeAlerts}
              </span>
            )}
            <div className="flex items-center gap-1 px-2 py-0.5 rounded-full bg-muted/50">
              {connected ? (
                <>
                  <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
                  <span className="text-[9px] text-emerald-400 font-semibold">LIVE</span>
                </>
              ) : (
                <>
                  <span className="w-1.5 h-1.5 rounded-full bg-red-400" />
                  <span className="text-[9px] text-red-400 font-semibold">OFF</span>
                </>
              )}
            </div>
          </div>
        </header>

        <main className="flex-1 overflow-auto p-3 pb-20 touch-manipulation">{children}</main>

        <nav className="fixed bottom-0 left-0 right-0 z-50 glass-bright border-t border-primary/10 flex items-center justify-around py-1 px-1 safe-area-bottom">
          {MOBILE_ITEMS.map((item) => {
            const active = isActive(item.href);
            const Icon = item.icon;
            const badge = item.badgeKey ? badges[item.badgeKey] : 0;
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`flex flex-col items-center gap-0.5 min-w-[44px] min-h-[44px] justify-center px-3 py-1 rounded-lg transition-colors relative ${
                  active
                    ? item.href === "/command-center"
                      ? "text-teal-300 bg-gradient-to-b from-teal-500/25 to-violet-500/10 border border-teal-500/20"
                      : "text-teal-400 bg-teal-500/10"
                    : "text-muted-foreground hover:text-foreground"
                }`}
              >
                <div className="relative">
                  <Icon className="h-5 w-5" />
                  {badge > 0 && (
                    <span className="absolute -top-1.5 -right-2.5 min-w-[14px] h-[14px] flex items-center justify-center text-[8px] font-bold bg-red-500 text-white rounded-full px-0.5">
                      {badge > 99 ? "99+" : badge}
                    </span>
                  )}
                </div>
                <span className="text-[9px] font-medium">{item.label}</span>
              </Link>
            );
          })}
        </nav>

      <UserManual open={manualOpen} onClose={() => setManualOpen(false)} />
      </div>
    );
  }

  /* ─── Desktop / Tablet ─── */
  return (
    <div className="min-h-screen flex bg-background">
      <aside
        onMouseEnter={() => screen === "tablet" && setHovered(true)}
        onMouseLeave={() => screen === "tablet" && setHovered(false)}
        className={`sticky top-0 h-screen flex flex-col border-r border-border/40 bg-card/50 backdrop-blur-xl transition-all duration-300 z-40 ${
          sidebarExpanded ? "w-[320px]" : "w-[60px]"
        }`}
      >
        <div
          className={`flex border-b border-border/30 items-center justify-center ${
            sidebarExpanded ? "px-3 py-4" : "px-2 py-3"
          }`}
        >
          {sidebarExpanded ? (
            <button
              type="button"
              onClick={() => setManualOpen(true)}
              title="Open user guide"
              className="flex items-center justify-center w-full rounded-lg hover:opacity-80 transition-opacity focus:outline-none focus-visible:ring-2 focus-visible:ring-teal-500/40"
            >
              <TelcortexLogo variant="sidebarExpanded" />
            </button>
          ) : (
            <button
              type="button"
              onClick={() => setManualOpen(true)}
              title="Open user guide"
              className="flex items-center justify-center rounded-lg hover:opacity-80 transition-opacity focus:outline-none focus-visible:ring-2 focus-visible:ring-teal-500/40"
            >
              <TelcortexLogo variant="sidebarCollapsed" />
            </button>
          )}
        </div>

        <nav className="flex-1 py-2 px-2 overflow-y-auto">
          {NAV_GROUPS.map((group, gi) => (
            <div key={group.title} className={gi > 0 ? "mt-3 pt-2 border-t border-border/25" : ""}>
              {sidebarExpanded && (
                <p className="px-3 mb-1.5 text-[9px] font-bold uppercase tracking-wider text-muted-foreground/80">
                  {group.title}
                </p>
              )}
              <div className="space-y-0.5">
                {group.items.map((item) => {
                  const active = isActive(item.href);
                  const Icon = item.icon;
                  const badge = item.badgeKey ? badges[item.badgeKey] : 0;
                  return (
                    <Link
                      key={item.href}
                      href={item.href}
                      title={!sidebarExpanded ? item.label : undefined}
                      className={`group flex items-center gap-2.5 rounded-lg transition-all duration-150 relative min-h-[36px] ${
                        !sidebarExpanded ? "justify-center px-2 py-2.5" : "px-3 py-2"
                      } ${
                        active
                          ? item.href === "/command-center"
                            ? "bg-gradient-to-r from-teal-500/20 to-violet-500/10 text-teal-300 border border-teal-400/30 shadow-[0_0_20px_-8px_rgba(20,184,166,0.5)]"
                            : "bg-teal-500/15 text-teal-400 border border-teal-500/25"
                          : "text-muted-foreground hover:text-foreground hover:bg-muted/40 border border-transparent"
                      }`}
                    >
                      <div className="relative shrink-0">
                        <Icon className={`h-[18px] w-[18px] ${active ? "text-teal-400" : ""}`} />
                        {badge > 0 && (
                          <span className="absolute -top-1.5 -right-2 min-w-[16px] h-[16px] flex items-center justify-center text-[9px] font-bold bg-red-500 text-white rounded-full px-0.5 leading-none">
                            {badge > 99 ? "99+" : badge}
                          </span>
                        )}
                      </div>
                      {sidebarExpanded && <span className="text-[13px] font-medium truncate">{item.label}</span>}
                      {active && sidebarExpanded && (
                        <div className="absolute left-0 top-1/2 -translate-y-1/2 w-[3px] h-5 rounded-r-full bg-teal-400" />
                      )}
                    </Link>
                  );
                })}
              </div>
            </div>
          ))}
        </nav>

        <div className="border-t border-border/30 p-2 space-y-1.5">
          {/* Theme + Sound toggles */}
          <div className={`flex items-center ${sidebarExpanded ? "gap-1" : "flex-col gap-1"}`}>
            <button
              onClick={toggleTheme}
              title={theme === "dark" ? "Switch to light" : "Switch to dark"}
              className={`flex items-center gap-2 rounded-lg text-muted-foreground hover:text-foreground hover:bg-muted/40 transition-colors ${
                sidebarExpanded ? "px-2 py-1.5 flex-1" : "p-2"
              }`}
            >
              <ThemeIcon className="h-3.5 w-3.5 shrink-0" />
              {sidebarExpanded && <span className="text-[11px]">{theme === "dark" ? "Light Mode" : "Dark Mode"}</span>}
            </button>
            <button
              onClick={toggleSound}
              title={soundEnabled ? "Mute alert sounds" : "Unmute alert sounds"}
              className={`flex items-center gap-2 rounded-lg text-muted-foreground hover:text-foreground hover:bg-muted/40 transition-colors ${
                sidebarExpanded ? "px-2 py-1.5" : "p-2"
              }`}
            >
              <SoundIcon className="h-3.5 w-3.5 shrink-0" />
            </button>
          </div>

          {/* Connection status */}
          <div className={`flex items-center gap-2 px-2 py-1.5 rounded-lg bg-muted/30 ${!sidebarExpanded ? "justify-center" : ""}`}>
            {connected ? (
              <>
                <span className="flex items-center gap-1.5 shrink-0">
                  <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
                  <Wifi className="h-3.5 w-3.5 text-emerald-400" />
                </span>
                {sidebarExpanded && <span className="text-[10px] text-emerald-400 font-semibold">LIVE</span>}
              </>
            ) : (
              <>
                <span className="flex items-center gap-1.5 shrink-0">
                  <span className="w-2 h-2 rounded-full bg-red-400" />
                  <WifiOff className="h-3.5 w-3.5 text-red-400" />
                </span>
                {sidebarExpanded && <span className="text-[10px] text-red-400 font-semibold">Disconnected</span>}
              </>
            )}
          </div>

          {screen === "desktop" && (
            <button
              onClick={() => setCollapsed((c) => !c)}
              className="w-full flex items-center justify-center gap-2 px-2 py-1.5 rounded-lg text-muted-foreground hover:text-foreground hover:bg-muted/40 transition-colors min-h-[36px]"
            >
              {collapsed ? <ChevronRight className="h-4 w-4" /> : <><ChevronLeft className="h-4 w-4" /><span className="text-[11px]">Collapse</span></>}
            </button>
          )}
        </div>
      </aside>

      <div className="flex-1 flex flex-col min-w-0">
        <header className="sticky top-0 z-30 glass-bright border-b border-primary/10 px-4 md:px-6 py-2.5 flex items-center justify-between">
          <h2 className="text-sm font-semibold text-foreground">{pageTitle}</h2>
          <div className="flex items-center gap-3">
            {operators.length > 0 && (
              <select
                value={operatorId}
                onChange={(e) => handleOperatorChange(e.target.value)}
                className="rounded-md border border-border/30 bg-card/30 px-2 py-1 text-[10px] font-semibold text-foreground/80 focus:outline-none focus:ring-1 focus:ring-teal-500/40 transition-colors"
                title="Switch operator context"
              >
                <option value="default">All Operators</option>
                {operators.map((op) => (
                  <option key={op.id} value={op.id}>{op.name}</option>
                ))}
              </select>
            )}
            {activeAlerts > 0 && (
              <Link href="/alerts" className="flex items-center gap-1.5 text-[11px] font-semibold text-red-400 bg-red-500/15 px-2.5 py-1 rounded-full hover:bg-red-500/25 transition-colors animate-pulse min-h-[28px]">
                <span className="w-1.5 h-1.5 rounded-full bg-red-400" />
                {activeAlerts} Alert{activeAlerts !== 1 ? "s" : ""}
              </Link>
            )}
            <button onClick={toggleSound} title={soundEnabled ? "Mute" : "Unmute"} className="p-1.5 rounded-lg text-muted-foreground hover:text-foreground hover:bg-muted/40 transition-colors">
              <SoundIcon className="h-3.5 w-3.5" />
            </button>
            <button onClick={toggleTheme} title="Toggle theme" className="p-1.5 rounded-lg text-muted-foreground hover:text-foreground hover:bg-muted/40 transition-colors">
              <ThemeIcon className="h-3.5 w-3.5" />
            </button>
            <div className="flex items-center gap-1.5 px-2 py-1 rounded-full bg-muted/50">
              {connected ? (
                <>
                  <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
                  <Wifi className="h-3 w-3 text-emerald-400" />
                </>
              ) : (
                <>
                  <span className="w-1.5 h-1.5 rounded-full bg-red-400" />
                  <WifiOff className="h-3 w-3 text-red-400" />
                </>
              )}
            </div>
          </div>
        </header>

        <main className="flex-1 overflow-auto p-3 md:p-4 lg:p-6">{children}</main>
      </div>

      <UserManual open={manualOpen} onClose={() => setManualOpen(false)} />
    </div>
  );
}
