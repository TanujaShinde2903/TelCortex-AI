"use client";

import { useEffect, useState, useCallback } from "react";
import {
  Smartphone, Wifi, WifiOff, ShieldOff, Search,
  Plus, Loader2, RefreshCw, CircleDot,
} from "lucide-react";
import { apiFetch } from "@/lib/utils";
import { useDashboardContext } from "@/contexts/DashboardContext";

interface SIMCard {
  id: number;
  iccid: string;
  imsi: string | null;
  msisdn: string | null;
  sim_type: string;
  status: string;
  subscriber_id: string | null;
  activated_at: string | null;
  suspended_at: string | null;
  blocked_at: string | null;
  blocked_reason: string | null;
  created_at: string;
}

interface SIMStats {
  total: number;
  by_status: Record<string, number>;
  by_type: Record<string, number>;
}

const STATUS_CONFIG: Record<string, { color: string; icon: typeof Wifi; label: string }> = {
  inactive: { color: "text-gray-400 bg-gray-500/10 border-gray-500/30", icon: CircleDot, label: "Inactive" },
  active: { color: "text-emerald-400 bg-emerald-500/10 border-emerald-500/30", icon: Wifi, label: "Active" },
  suspended: { color: "text-amber-400 bg-amber-500/10 border-amber-500/30", icon: WifiOff, label: "Suspended" },
  blocked: { color: "text-red-400 bg-red-500/10 border-red-500/30", icon: ShieldOff, label: "Blocked" },
  deactivated: { color: "text-gray-500 bg-gray-500/10 border-gray-500/30", icon: WifiOff, label: "Deactivated" },
};

export default function SIMPage() {
  const { refreshKey } = useDashboardContext();
  const [sims, setSims] = useState<SIMCard[]>([]);
  const [stats, setStats] = useState<SIMStats | null>(null);
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState("");
  const [search, setSearch] = useState("");
  const [searchInput, setSearchInput] = useState("");
  const [showProvision, setShowProvision] = useState(false);
  const [actionLoading, setActionLoading] = useState<number | null>(null);

  // Provision form state
  const [newSim, setNewSim] = useState({ iccid: "", imsi: "", msisdn: "", sim_type: "physical", subscriber_id: "" });

  const fetchData = useCallback(async () => {
    try {
      const params = new URLSearchParams();
      if (filter) params.set("status", filter);
      if (search) params.set("search", search);
      const qs = params.toString();

      const [simRes, statRes] = await Promise.all([
        apiFetch<{ items: SIMCard[] }>(`/api/sim/${qs ? `?${qs}` : ""}`),
        apiFetch<SIMStats>("/api/sim/stats"),
      ]);
      setSims(simRes.data.items || []);
      setStats(statRes.data);
    } catch { /* ignore */ } finally {
      setLoading(false);
    }
  }, [filter, search]);

  useEffect(() => { fetchData(); }, [fetchData, refreshKey]);

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    setSearch(searchInput);
  };

  const handleProvision = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiFetch("/api/sim/provision", {
        method: "POST",
        body: JSON.stringify(newSim),
      });
      setShowProvision(false);
      setNewSim({ iccid: "", imsi: "", msisdn: "", sim_type: "physical", subscriber_id: "" });
      fetchData();
    } catch { /* ignore */ }
  };

  const simAction = async (iccid: string, action: string, id: number) => {
    setActionLoading(id);
    try {
      await apiFetch(`/api/sim/${iccid}/${action}`, { method: "POST", body: JSON.stringify({}) });
      await fetchData();
    } catch { /* ignore */ } finally {
      setActionLoading(null);
    }
  };

  const formatDate = (iso: string | null) => {
    if (!iso) return "—";
    return new Date(iso).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
  };

  return (
    <div className="max-w-[1600px] mx-auto space-y-5">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-semibold text-foreground">SIM Management</h2>
          <p className="text-xs text-muted-foreground">Track and manage SIM/eSIM lifecycle across the network</p>
        </div>
        <div className="flex items-center gap-2">
          <button onClick={() => setShowProvision(!showProvision)} className="flex items-center gap-1.5 text-[11px] px-3 py-1.5 rounded-lg bg-teal-500/10 border border-teal-500/30 text-teal-400 hover:bg-teal-500/20 transition-colors">
            <Plus className="h-3 w-3" />
            Provision SIM
          </button>
          <button onClick={fetchData} className="flex items-center gap-1.5 text-[11px] px-3 py-1.5 rounded-lg border border-border/30 text-muted-foreground hover:text-foreground hover:bg-muted/40 transition-colors">
            <RefreshCw className="h-3 w-3" />
            Refresh
          </button>
        </div>
      </div>

      {/* Stats */}
      {stats && (
        <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
          <StatCard label="Total SIMs" value={stats.total} accent="from-teal-500/20 to-teal-500/5" color="text-teal-400" />
          <StatCard label="Active" value={stats.by_status.active || 0} accent="from-emerald-500/20 to-emerald-500/5" color="text-emerald-400" />
          <StatCard label="Suspended" value={stats.by_status.suspended || 0} accent="from-amber-500/20 to-amber-500/5" color="text-amber-400" />
          <StatCard label="Blocked" value={stats.by_status.blocked || 0} accent="from-red-500/20 to-red-500/5" color="text-red-400" />
          <StatCard label="eSIMs" value={stats.by_type.esim || 0} accent="from-violet-500/20 to-violet-500/5" color="text-violet-400" />
        </div>
      )}

      {/* Provision form */}
      {showProvision && (
        <div className="glass rounded-xl p-4 border border-teal-500/20 bg-teal-500/[0.02]">
          <h3 className="text-sm font-semibold text-foreground mb-3">Provision New SIM</h3>
          <form onSubmit={handleProvision} className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <input
              value={newSim.iccid}
              onChange={(e) => setNewSim({ ...newSim, iccid: e.target.value })}
              placeholder="ICCID *"
              required
              className="text-[12px] px-3 py-2 rounded-lg bg-muted/30 border border-border/30 text-foreground placeholder:text-muted-foreground outline-none focus:border-teal-500/40"
            />
            <input
              value={newSim.imsi}
              onChange={(e) => setNewSim({ ...newSim, imsi: e.target.value })}
              placeholder="IMSI"
              className="text-[12px] px-3 py-2 rounded-lg bg-muted/30 border border-border/30 text-foreground placeholder:text-muted-foreground outline-none focus:border-teal-500/40"
            />
            <input
              value={newSim.msisdn}
              onChange={(e) => setNewSim({ ...newSim, msisdn: e.target.value })}
              placeholder="MSISDN (Phone Number)"
              className="text-[12px] px-3 py-2 rounded-lg bg-muted/30 border border-border/30 text-foreground placeholder:text-muted-foreground outline-none focus:border-teal-500/40"
            />
            <input
              value={newSim.subscriber_id}
              onChange={(e) => setNewSim({ ...newSim, subscriber_id: e.target.value })}
              placeholder="Subscriber ID"
              className="text-[12px] px-3 py-2 rounded-lg bg-muted/30 border border-border/30 text-foreground placeholder:text-muted-foreground outline-none focus:border-teal-500/40"
            />
            <select
              value={newSim.sim_type}
              onChange={(e) => setNewSim({ ...newSim, sim_type: e.target.value })}
              className="text-[12px] px-3 py-2 rounded-lg bg-muted/30 border border-border/30 text-foreground outline-none focus:border-teal-500/40"
            >
              <option value="physical">Physical SIM</option>
              <option value="esim">eSIM</option>
            </select>
            <button type="submit" className="text-[12px] px-4 py-2 rounded-lg bg-teal-500/15 text-teal-400 border border-teal-500/30 hover:bg-teal-500/25 transition-colors">
              Create SIM
            </button>
          </form>
        </div>
      )}

      {/* Filters + Search */}
      <div className="flex items-center gap-3 flex-wrap">
        <div className="flex items-center gap-2">
          {["", "active", "inactive", "suspended", "blocked", "deactivated"].map((s) => (
            <button
              key={s}
              onClick={() => setFilter(s)}
              className={`text-[11px] px-3 py-1.5 rounded-lg border transition-colors ${
                filter === s
                  ? "border-teal-500/30 bg-teal-500/10 text-teal-400"
                  : "border-border/30 text-muted-foreground hover:text-foreground hover:bg-muted/40"
              }`}
            >
              {s ? STATUS_CONFIG[s]?.label || s : "All"}
            </button>
          ))}
        </div>
        <form onSubmit={handleSearch} className="flex items-center gap-2 ml-auto">
          <div className="flex items-center gap-2 bg-muted/20 rounded-lg px-3 py-1.5 border border-border/30 focus-within:border-teal-500/40">
            <Search className="h-3 w-3 text-muted-foreground" />
            <input
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="ICCID, MSISDN, or IMSI..."
              className="bg-transparent text-[12px] text-foreground placeholder:text-muted-foreground outline-none w-48"
            />
          </div>
          <button type="submit" className="text-[11px] px-3 py-1.5 rounded-lg bg-teal-500/10 text-teal-400 border border-teal-500/30 hover:bg-teal-500/20 transition-colors">
            Search
          </button>
        </form>
      </div>

      {/* SIM Table */}
      {loading ? (
        <div className="flex items-center justify-center py-16">
          <Loader2 className="h-6 w-6 text-teal-400 animate-spin" />
        </div>
      ) : sims.length === 0 ? (
        <div className="text-center py-16 text-muted-foreground">
          <Smartphone className="h-10 w-10 mx-auto mb-3 opacity-30" />
          <p className="text-sm">No SIM cards found</p>
          <p className="text-xs mt-1">Use &quot;Provision SIM&quot; to add new SIM cards</p>
        </div>
      ) : (
        <div className="glass rounded-xl border border-border/30 overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full">
              <thead>
                <tr className="border-b border-border/30 bg-muted/10">
                  <th className="text-left text-[11px] font-semibold text-muted-foreground px-4 py-2.5">ICCID</th>
                  <th className="text-left text-[11px] font-semibold text-muted-foreground px-4 py-2.5">MSISDN</th>
                  <th className="text-left text-[11px] font-semibold text-muted-foreground px-4 py-2.5">Type</th>
                  <th className="text-left text-[11px] font-semibold text-muted-foreground px-4 py-2.5">Status</th>
                  <th className="text-left text-[11px] font-semibold text-muted-foreground px-4 py-2.5">Subscriber</th>
                  <th className="text-left text-[11px] font-semibold text-muted-foreground px-4 py-2.5">Created</th>
                  <th className="text-right text-[11px] font-semibold text-muted-foreground px-4 py-2.5">Actions</th>
                </tr>
              </thead>
              <tbody>
                {sims.map((sim) => {
                  const cfg = STATUS_CONFIG[sim.status] || STATUS_CONFIG.inactive;
                  const Icon = cfg.icon;
                  return (
                    <tr key={sim.id} className="border-b border-border/20 hover:bg-muted/10 transition-colors">
                      <td className="px-4 py-2.5">
                        <span className="text-[12px] font-mono text-foreground">{sim.iccid}</span>
                      </td>
                      <td className="px-4 py-2.5">
                        <span className="text-[12px] text-foreground">{sim.msisdn || "—"}</span>
                      </td>
                      <td className="px-4 py-2.5">
                        <span className={`text-[10px] font-semibold px-2 py-0.5 rounded-full border ${
                          sim.sim_type === "esim"
                            ? "text-violet-400 bg-violet-500/10 border-violet-500/30"
                            : "text-blue-400 bg-blue-500/10 border-blue-500/30"
                        }`}>
                          {sim.sim_type === "esim" ? "eSIM" : "Physical"}
                        </span>
                      </td>
                      <td className="px-4 py-2.5">
                        <span className={`inline-flex items-center gap-1 text-[10px] font-semibold px-2 py-0.5 rounded-full border ${cfg.color}`}>
                          <Icon className="h-2.5 w-2.5" />
                          {cfg.label}
                        </span>
                      </td>
                      <td className="px-4 py-2.5">
                        <span className="text-[12px] text-muted-foreground">{sim.subscriber_id || "—"}</span>
                      </td>
                      <td className="px-4 py-2.5">
                        <span className="text-[11px] text-muted-foreground">{formatDate(sim.created_at)}</span>
                      </td>
                      <td className="px-4 py-2.5 text-right">
                        <div className="flex items-center justify-end gap-1.5">
                          {actionLoading === sim.id ? (
                            <Loader2 className="h-3 w-3 text-teal-400 animate-spin" />
                          ) : (
                            <>
                              {sim.status === "inactive" && (
                                <button onClick={() => simAction(sim.iccid, "activate", sim.id)} className="text-[10px] px-2 py-0.5 rounded bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 hover:bg-emerald-500/20">
                                  Activate
                                </button>
                              )}
                              {sim.status === "active" && (
                                <button onClick={() => simAction(sim.iccid, "suspend", sim.id)} className="text-[10px] px-2 py-0.5 rounded bg-amber-500/10 text-amber-400 border border-amber-500/20 hover:bg-amber-500/20">
                                  Suspend
                                </button>
                              )}
                              {["active", "suspended"].includes(sim.status) && (
                                <button onClick={() => simAction(sim.iccid, "block", sim.id)} className="text-[10px] px-2 py-0.5 rounded bg-red-500/10 text-red-400 border border-red-500/20 hover:bg-red-500/20">
                                  Block
                                </button>
                              )}
                              {sim.status === "suspended" && (
                                <button onClick={() => simAction(sim.iccid, "activate", sim.id)} className="text-[10px] px-2 py-0.5 rounded bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 hover:bg-emerald-500/20">
                                  Reactivate
                                </button>
                              )}
                            </>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}

function StatCard({ label, value, accent, color }: { label: string; value: string | number; accent: string; color: string }) {
  return (
    <div className={`glass rounded-xl p-4 bg-gradient-to-br ${accent}`}>
      <p className="text-[11px] text-muted-foreground font-medium">{label}</p>
      <p className={`text-2xl font-bold mt-1 ${color}`}>{value}</p>
    </div>
  );
}
