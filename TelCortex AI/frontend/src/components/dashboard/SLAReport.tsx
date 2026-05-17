"use client";

import { useEffect } from "react";
import {
  AreaChart, Area, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
} from "recharts";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { ScrollArea } from "@/components/ui/scroll-area";
import { CheckCircle2, XCircle, FileCheck } from "lucide-react";
import { useApi } from "@/hooks/useApi";

interface TowerSLA {
  tower_id: string;
  success_rate: number;
  quality: number;
  drop_rate: number;
  latency: number;
  success_rate_ok: boolean;
  quality_ok: boolean;
  drop_rate_ok: boolean;
  latency_ok: boolean;
  compliant: boolean;
  violations: string[];
}

interface SLAData {
  towers: TowerSLA[];
  overall_compliance: number;
  compliant_count: number;
  non_compliant_count: number;
  total_towers: number;
  estimated_penalty: number;
  targets: {
    success_rate: number;
    quality: number;
    drop_rate_max: number;
    latency_max_ms: number;
    penalty_per_tower: number;
  };
}

interface SLATrend {
  batch_id: string;
  timestamp: string | null;
  compliance_pct: number;
  non_compliant: number;
  penalty: number;
}

function ComplianceGauge({ pct }: { pct: number }) {
  const radius = 50;
  const circumference = 2 * Math.PI * radius;
  const dashOffset = circumference - (pct / 100) * circumference;
  const color = pct >= 90 ? "#22c55e" : pct >= 70 ? "#eab308" : "#ef4444";

  return (
    <div className="flex flex-col items-center">
      <svg width={130} height={130} viewBox="0 0 130 130">
        <circle cx="65" cy="65" r={radius} fill="none" stroke="hsl(217, 33%, 17%)" strokeWidth="10" />
        <circle
          cx="65" cy="65" r={radius} fill="none"
          stroke={color} strokeWidth="10" strokeLinecap="round"
          strokeDasharray={circumference} strokeDashoffset={dashOffset}
          transform="rotate(-90 65 65)"
          style={{ transition: "stroke-dashoffset 0.5s" }}
        />
        <text x="65" y="60" textAnchor="middle" fill={color} fontSize="24" fontWeight="bold">
          {pct}%
        </text>
        <text x="65" y="78" textAnchor="middle" fill="#94a3b8" fontSize="10">
          Compliance
        </text>
      </svg>
    </div>
  );
}

function Check({ ok }: { ok: boolean }) {
  return ok
    ? <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
    : <XCircle className="h-3.5 w-3.5 text-red-400" />;
}

interface SLAReportProps {
  refreshKey: number;
}

export default function SLAReport({ refreshKey }: SLAReportProps) {
  const slaApi = useApi<SLAData>();
  const trendApi = useApi<SLATrend[]>();

  useEffect(() => {
    slaApi.execute("/api/metrics/sla");
    trendApi.execute("/api/metrics/sla/trend");
  }, [refreshKey]); // eslint-disable-line react-hooks/exhaustive-deps

  if (slaApi.loading && !slaApi.data) {
    return (
      <Card className="glass">
        <CardHeader><Skeleton className="h-5 w-40" /></CardHeader>
        <CardContent><Skeleton className="h-64 w-full" /></CardContent>
      </Card>
    );
  }

  const report = slaApi.data;
  const trend = (trendApi.data || []).map((t) => ({
    time: t.timestamp ? new Date(t.timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : t.batch_id,
    compliance: t.compliance_pct,
    penalty: t.penalty,
  }));

  if (!report || report.total_towers === 0) {
    return (
      <Card className="glass">
        <CardHeader>
          <CardTitle className="text-sm font-medium flex items-center gap-2">
            <FileCheck className="h-4 w-4 text-teal-400" />
            SLA Compliance
          </CardTitle>
        </CardHeader>
        <CardContent>
          <div className="flex items-center justify-center h-48 text-muted-foreground text-sm">
            No SLA data available yet — process data to see compliance
          </div>
        </CardContent>
      </Card>
    );
  }

  return (
    <Card className="glass">
      <CardHeader className="pb-2">
        <div className="flex items-center justify-between">
          <CardTitle className="text-sm font-medium flex items-center gap-2">
            <FileCheck className="h-4 w-4 text-teal-400" />
            SLA Compliance
          </CardTitle>
          <div className="flex gap-1.5">
            {report.estimated_penalty > 0 && (
              <Badge className="bg-red-500/20 text-red-300 text-[10px]">
                ${report.estimated_penalty.toLocaleString()} penalty
              </Badge>
            )}
            <Badge className={`text-[10px] ${
              report.overall_compliance >= 90 ? "bg-emerald-500/20 text-emerald-300" :
              report.overall_compliance >= 70 ? "bg-yellow-500/20 text-yellow-300" :
              "bg-red-500/20 text-red-300"
            }`}>
              {report.compliant_count}/{report.total_towers} compliant
            </Badge>
          </div>
        </div>
      </CardHeader>
      <CardContent>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div className="flex flex-col items-center justify-center">
            <ComplianceGauge pct={report.overall_compliance} />
            <div className="mt-2 text-center text-[10px] text-muted-foreground space-y-0.5">
              <p>Targets: SR {(report.targets.success_rate * 100).toFixed(0)}% | Quality {report.targets.quality} | Drop &lt;{(report.targets.drop_rate_max * 100).toFixed(0)}% | Latency &lt;{report.targets.latency_max_ms}ms</p>
            </div>
          </div>

          <div className="md:col-span-2">
            <ScrollArea className="h-[200px]">
              <table className="w-full text-[11px]">
                <thead>
                  <tr className="text-muted-foreground border-b border-border/30">
                    <th className="text-left py-1.5 px-1 font-medium">Tower</th>
                    <th className="text-center py-1.5 px-1 font-medium">Success</th>
                    <th className="text-center py-1.5 px-1 font-medium">Quality</th>
                    <th className="text-center py-1.5 px-1 font-medium">Drops</th>
                    <th className="text-center py-1.5 px-1 font-medium">Latency</th>
                    <th className="text-center py-1.5 px-1 font-medium">Status</th>
                  </tr>
                </thead>
                <tbody>
                  {report.towers.map((t) => (
                    <tr key={t.tower_id} className={`border-b border-border/10 ${!t.compliant ? "bg-red-500/5" : ""}`}>
                      <td className="py-1.5 px-1 font-medium">{t.tower_id}</td>
                      <td className="text-center py-1.5 px-1">
                        <div className="flex items-center justify-center gap-1">
                          <Check ok={t.success_rate_ok} />
                          <span>{(t.success_rate * 100).toFixed(1)}%</span>
                        </div>
                      </td>
                      <td className="text-center py-1.5 px-1">
                        <div className="flex items-center justify-center gap-1">
                          <Check ok={t.quality_ok} />
                          <span>{t.quality.toFixed(1)}</span>
                        </div>
                      </td>
                      <td className="text-center py-1.5 px-1">
                        <div className="flex items-center justify-center gap-1">
                          <Check ok={t.drop_rate_ok} />
                          <span>{(t.drop_rate * 100).toFixed(1)}%</span>
                        </div>
                      </td>
                      <td className="text-center py-1.5 px-1">
                        <div className="flex items-center justify-center gap-1">
                          <Check ok={t.latency_ok} />
                          <span>{t.latency.toFixed(0)}ms</span>
                        </div>
                      </td>
                      <td className="text-center py-1.5 px-1">
                        {t.compliant ? (
                          <Badge className="bg-emerald-500/20 text-emerald-300 text-[9px] px-1.5 py-0">Pass</Badge>
                        ) : (
                          <Badge className="bg-red-500/20 text-red-300 text-[9px] px-1.5 py-0">Fail</Badge>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </ScrollArea>
          </div>
        </div>

        {trend.length > 1 && (
          <div className="mt-4 pt-3 border-t border-border/30">
            <p className="text-[10px] text-muted-foreground mb-2 font-medium">Compliance Trend</p>
            <ResponsiveContainer width="100%" height={100}>
              <AreaChart data={trend}>
                <defs>
                  <linearGradient id="compGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#22c55e" stopOpacity={0.3} />
                    <stop offset="95%" stopColor="#22c55e" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="hsl(217, 33%, 17%)" />
                <XAxis dataKey="time" tick={{ fontSize: 9, fill: "hsl(215, 20%, 55%)" }} />
                <YAxis domain={[0, 100]} tick={{ fontSize: 9, fill: "hsl(215, 20%, 55%)" }} />
                <Tooltip
                  contentStyle={{ background: "hsl(222, 47%, 11%)", border: "1px solid hsl(217, 33%, 17%)", borderRadius: 8, fontSize: 11 }}
                  labelStyle={{ color: "#e2e8f0" }}
                />
                <Area type="monotone" dataKey="compliance" stroke="#22c55e" fill="url(#compGrad)" strokeWidth={2} name="Compliance %" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
