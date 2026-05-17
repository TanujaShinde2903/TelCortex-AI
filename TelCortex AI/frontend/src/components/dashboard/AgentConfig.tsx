"use client";

import { useEffect, useState, useCallback } from "react";
import {
  Shield, Wifi, DollarSign, Activity, UserMinus,
  Save, RotateCcw, Loader2, Settings2, Sparkles, Cpu, Power,
} from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useApi } from "@/hooks/useApi";
import { API_URL } from "@/lib/utils";

interface ThresholdMeta {
  label: string;
  type: "number" | "list";
  description: string;
}

interface AgentConfigData {
  id?: number;
  agent_type: string;
  thresholds: Record<string, number | string | string[]>;
  defaults: Record<string, number | string | string[]>;
  meta: Record<string, ThresholdMeta>;
  is_enabled: boolean;
  updated_at: string | null;
  updated_by: string | null;
}

const AGENT_INFO: Record<string, { label: string; icon: React.ElementType; color: string }> = {
  fraud_detection: { label: "Fraud Detection", icon: Shield, color: "text-red-400" },
  network_anomaly: { label: "Network Anomaly", icon: Wifi, color: "text-blue-400" },
  revenue_leakage: { label: "Revenue Leakage", icon: DollarSign, color: "text-emerald-400" },
  qos_monitor: { label: "QoS Monitor", icon: Activity, color: "text-amber-400" },
  churn_prediction: { label: "Churn Prediction", icon: UserMinus, color: "text-purple-400" },
};

interface AgentConfigProps {
  refreshKey?: number;
}

export default function AgentConfig({ refreshKey }: AgentConfigProps) {
  const configsApi = useApi<AgentConfigData[]>();
  const [editState, setEditState] = useState<Record<string, Record<string, string>>>({});
  const [saving, setSaving] = useState<string | null>(null);
  const [resetting, setResetting] = useState(false);
  const [toast, setToast] = useState<{ msg: string; ok: boolean } | null>(null);
  const [groqActive, setGroqActive] = useState(false);

  const loadConfigs = useCallback(() => {
    configsApi.execute("/api/agents/config/");
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => { loadConfigs(); }, [refreshKey]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    fetch(`${API_URL}/api/health`)
      .then((r) => r.json())
      .then(() => {
        fetch(`${API_URL}/api/query/`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ question: "test" }),
        })
          .then((r) => r.json())
          .then((j) => {
            if (j.data?.engine === "llm") setGroqActive(true);
          })
          .catch(() => {});
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (configsApi.data) {
      const init: Record<string, Record<string, string>> = {};
      for (const cfg of configsApi.data) {
        const fields: Record<string, string> = {};
        for (const [key, val] of Object.entries(cfg.thresholds)) {
          fields[key] = Array.isArray(val) ? val.join(", ") : String(val);
        }
        init[cfg.agent_type] = fields;
      }
      setEditState(init);
    }
  }, [configsApi.data]);

  const showToast = (msg: string, ok: boolean) => {
    setToast({ msg, ok });
    setTimeout(() => setToast(null), 3000);
  };

  const handleFieldChange = (agent: string, key: string, value: string) => {
    setEditState((prev) => ({
      ...prev,
      [agent]: { ...prev[agent], [key]: value },
    }));
  };

  const handleSave = async (agent: string, meta: Record<string, ThresholdMeta>) => {
    setSaving(agent);
    try {
      const fields = editState[agent] || {};
      const thresholds: Record<string, unknown> = {};
      for (const [key, raw] of Object.entries(fields)) {
        const m = meta[key];
        if (m?.type === "list") {
          thresholds[key] = raw.split(",").map((s) => s.trim()).filter(Boolean);
        } else {
          const num = parseFloat(raw);
          thresholds[key] = isNaN(num) ? raw : num;
        }
      }
      const res = await fetch(`${API_URL}/api/agents/config/${agent}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ thresholds }),
      });
      if (res.ok) {
        showToast(`${AGENT_INFO[agent]?.label || agent} config saved`, true);
        loadConfigs();
      } else {
        const err = await res.json().catch(() => ({ message: "Save failed" }));
        showToast(err.message || "Save failed", false);
      }
    } catch {
      showToast("Network error", false);
    } finally {
      setSaving(null);
    }
  };

  const handleReset = async () => {
    setResetting(true);
    try {
      const res = await fetch(`${API_URL}/api/agents/config/reset`, { method: "POST" });
      if (res.ok) {
        showToast("All configs reset to defaults", true);
        loadConfigs();
      } else {
        showToast("Reset failed", false);
      }
    } catch {
      showToast("Network error", false);
    } finally {
      setResetting(false);
    }
  };

  const configs = configsApi.data || [];

  return (
    <Card className="glass">
      <CardHeader className="pb-3">
        <div className="flex items-center justify-between">
          <CardTitle className="text-sm font-medium flex items-center gap-2">
            <div className="p-1 rounded-md bg-violet-500/15">
              <Settings2 className="h-3.5 w-3.5 text-violet-400" />
            </div>
            Agent Configuration
          </CardTitle>
          <div className="flex items-center gap-2">
            <Badge
              variant="outline"
              className={`text-[9px] gap-0.5 ${
                groqActive
                  ? "border-purple-500/40 text-purple-400"
                  : "border-zinc-500/40 text-zinc-400"
              }`}
            >
              {groqActive ? (
                <><Sparkles className="h-2.5 w-2.5" /> Groq LLM Active</>
              ) : (
                <><Cpu className="h-2.5 w-2.5" /> Rule-based Engine</>
              )}
            </Badge>
            <Button
              size="sm"
              variant="outline"
              className="h-6 text-[10px] px-2 gap-1"
              onClick={handleReset}
              disabled={resetting}
            >
              {resetting ? <Loader2 className="h-3 w-3 animate-spin" /> : <RotateCcw className="h-3 w-3" />}
              Reset All
            </Button>
          </div>
        </div>
      </CardHeader>

      <CardContent>
        {toast && (
          <div
            className={`mb-3 px-3 py-1.5 rounded-lg text-xs border ${
              toast.ok
                ? "bg-emerald-500/10 border-emerald-500/30 text-emerald-400"
                : "bg-red-500/10 border-red-500/30 text-red-400"
            }`}
          >
            {toast.msg}
          </div>
        )}

        {configsApi.loading && !configsApi.data ? (
          <div className="flex items-center justify-center py-8 gap-2 text-xs text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin" /> Loading configs...
          </div>
        ) : configs.length === 0 ? (
          <p className="text-xs text-muted-foreground text-center py-6">No agent configs found</p>
        ) : (
          <Tabs defaultValue={configs[0]?.agent_type} className="w-full">
            <TabsList className="w-full justify-start gap-1 bg-transparent h-auto flex-wrap mb-3">
              {configs.map((cfg) => {
                const info = AGENT_INFO[cfg.agent_type];
                const Icon = info?.icon || Activity;
                return (
                  <TabsTrigger
                    key={cfg.agent_type}
                    value={cfg.agent_type}
                    className="text-[10px] gap-1 px-2 py-1 data-[state=active]:bg-muted/60 rounded-lg"
                  >
                    <Icon className={`h-3 w-3 ${info?.color || "text-foreground"}`} />
                    {info?.label?.split(" ")[0] || cfg.agent_type}
                  </TabsTrigger>
                );
              })}
            </TabsList>

            {configs.map((cfg) => {
              const info = AGENT_INFO[cfg.agent_type];
              const Icon = info?.icon || Activity;
              const fields = editState[cfg.agent_type] || {};
              const meta = cfg.meta || {};

              return (
                <TabsContent key={cfg.agent_type} value={cfg.agent_type} className="mt-0">
                  <div className="flex items-center justify-between mb-3">
                    <div className="flex items-center gap-2">
                      <Icon className={`h-4 w-4 ${info?.color || ""}`} />
                      <span className="text-xs font-medium">{info?.label || cfg.agent_type}</span>
                      <Badge
                        variant="outline"
                        className={`text-[9px] ${
                          cfg.is_enabled
                            ? "border-emerald-500/30 text-emerald-400"
                            : "border-red-500/30 text-red-400"
                        }`}
                      >
                        <Power className="h-2.5 w-2.5 mr-0.5" />
                        {cfg.is_enabled ? "Enabled" : "Disabled"}
                      </Badge>
                    </div>
                    <Button
                      size="sm"
                      className="h-6 text-[10px] px-2 gap-1"
                      onClick={() => handleSave(cfg.agent_type, meta)}
                      disabled={saving === cfg.agent_type}
                    >
                      {saving === cfg.agent_type ? (
                        <Loader2 className="h-3 w-3 animate-spin" />
                      ) : (
                        <Save className="h-3 w-3" />
                      )}
                      Save
                    </Button>
                  </div>

                  <ScrollArea className="h-[250px]">
                    <div className="space-y-2.5 pr-3">
                      {Object.keys(cfg.defaults).map((key) => {
                        const m = meta[key];
                        const defaultVal = cfg.defaults[key];
                        const currentVal = fields[key] ?? "";
                        const isDefault = String(currentVal) === (Array.isArray(defaultVal) ? defaultVal.join(", ") : String(defaultVal));

                        return (
                          <div key={key} className="space-y-1">
                            <div className="flex items-center justify-between">
                              <label className="text-[10px] font-medium text-foreground">
                                {m?.label || key}
                              </label>
                              {!isDefault && (
                                <Badge variant="outline" className="text-[8px] border-amber-500/30 text-amber-400 px-1">
                                  Modified
                                </Badge>
                              )}
                            </div>
                            <Input
                              value={currentVal}
                              onChange={(e) => handleFieldChange(cfg.agent_type, key, e.target.value)}
                              className="text-xs h-7 font-mono"
                              placeholder={Array.isArray(defaultVal) ? defaultVal.join(", ") : String(defaultVal)}
                            />
                            <p className="text-[9px] text-muted-foreground">
                              {m?.description || key} — Default: {Array.isArray(defaultVal) ? defaultVal.join(", ") : String(defaultVal)}
                            </p>
                          </div>
                        );
                      })}
                    </div>
                  </ScrollArea>

                  {cfg.updated_at && (
                    <p className="text-[9px] text-muted-foreground mt-2 pt-2 border-t border-border/30">
                      Last updated: {new Date(cfg.updated_at).toLocaleString()}
                      {cfg.updated_by ? ` by ${cfg.updated_by}` : ""}
                    </p>
                  )}
                </TabsContent>
              );
            })}
          </Tabs>
        )}
      </CardContent>
    </Card>
  );
}
