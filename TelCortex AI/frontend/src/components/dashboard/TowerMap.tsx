"use client";

import { useEffect, useState, useMemo } from "react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { MapPin, Wifi } from "lucide-react";
import { useApi } from "@/hooks/useApi";
import { useTheme } from "@/contexts/ThemeContext";
import dynamic from "next/dynamic";

const MapContainer = dynamic(
  () => import("react-leaflet").then((m) => m.MapContainer),
  { ssr: false }
);
const TileLayer = dynamic(
  () => import("react-leaflet").then((m) => m.TileLayer),
  { ssr: false }
);
const CircleMarker = dynamic(
  () => import("react-leaflet").then((m) => m.CircleMarker),
  { ssr: false }
);
const Popup = dynamic(
  () => import("react-leaflet").then((m) => m.Popup),
  { ssr: false }
);
const FitBounds = dynamic(
  () => import("./TowerMapFitBounds").then((m) => m.default),
  { ssr: false }
);

interface TowerData {
  tower_id: string;
  name: string;
  latitude: number;
  longitude: number;
  region: string;
  status: string;
  health: string;
  signal: number;
  drop_rate: number;
  quality: number;
  latency: number;
  active_connections: number;
  success_rate: number;
}

const healthColor: Record<string, string> = {
  active: "#22c55e",
  degraded: "#eab308",
  critical: "#ef4444",
  offline: "#6b7280",
};

const healthBadge: Record<string, { label: string; class: string }> = {
  active: { label: "Healthy", class: "bg-emerald-500/20 text-emerald-300" },
  degraded: { label: "Degraded", class: "bg-yellow-500/20 text-yellow-300" },
  critical: { label: "Critical", class: "bg-red-500/20 text-red-300" },
  offline: { label: "Offline", class: "bg-gray-500/20 text-gray-300" },
};

interface TowerMapProps {
  refreshKey: number;
}

export default function TowerMap({ refreshKey }: TowerMapProps) {
  const api = useApi<TowerData[]>();
  const { theme } = useTheme();
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
  }, []);

  useEffect(() => {
    api.execute("/api/towers/");
  }, [refreshKey]); // eslint-disable-line react-hooks/exhaustive-deps

  const towers = api.data || [];
  const center = useMemo(() => {
    if (towers.length === 0) return [20.5937, 78.9629] as [number, number];
    const avgLat = towers.reduce((s, t) => s + t.latitude, 0) / towers.length;
    const avgLng = towers.reduce((s, t) => s + t.longitude, 0) / towers.length;
    return [avgLat, avgLng] as [number, number];
  }, [towers]);

  const stats = useMemo(() => {
    const active = towers.filter((t) => t.health === "active").length;
    const degraded = towers.filter((t) => t.health === "degraded").length;
    const critical = towers.filter((t) => t.health === "critical").length;
    return { active, degraded, critical, total: towers.length };
  }, [towers]);

  if (api.loading && !api.data) {
    return (
      <Card className="glass">
        <CardHeader><Skeleton className="h-5 w-40" /></CardHeader>
        <CardContent><Skeleton className="h-[350px] w-full rounded-lg" /></CardContent>
      </Card>
    );
  }

  return (
    <Card className="glass">
      <CardHeader className="pb-2">
        <div className="flex items-center justify-between">
          <CardTitle className="text-sm font-medium flex items-center gap-2">
            <MapPin className="h-4 w-4 text-teal-400" />
            Tower Map
          </CardTitle>
          <div className="flex gap-2 text-[10px]">
            {stats.active > 0 && (
              <Badge className="bg-emerald-500/20 text-emerald-300 text-[10px]">
                {stats.active} healthy
              </Badge>
            )}
            {stats.degraded > 0 && (
              <Badge className="bg-yellow-500/20 text-yellow-300 text-[10px]">
                {stats.degraded} degraded
              </Badge>
            )}
            {stats.critical > 0 && (
              <Badge className="bg-red-500/20 text-red-300 text-[10px]">
                {stats.critical} critical
              </Badge>
            )}
          </div>
        </div>
      </CardHeader>
      <CardContent>
        {towers.length === 0 ? (
          <div className="flex items-center justify-center h-[350px] text-muted-foreground text-sm">
            <div className="text-center">
              <Wifi className="h-8 w-8 mx-auto mb-2 opacity-30" />
              <p>No tower data available</p>
              <p className="text-xs mt-1">Generate demo data to see tower locations</p>
            </div>
          </div>
        ) : mounted ? (
          <div className="h-[300px] md:h-[350px] rounded-lg overflow-hidden border border-border/30">
            <link
              rel="stylesheet"
              href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"
              crossOrigin=""
            />
            <MapContainer
              center={center}
              zoom={5}
              minZoom={3}
              maxZoom={13}
              style={{ height: "100%", width: "100%", background: theme === "dark" ? "#0f1729" : "#f0f0f0" }}
              scrollWheelZoom={true}
            >
              <TileLayer
                attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OSM</a>'
                url={theme === "dark"
                  ? "https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png"
                  : "https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png"
                }
              />
              <FitBounds points={towers.map((t) => [t.latitude, t.longitude])} />
              {towers.map((tower) => {
                const color = healthColor[tower.health] || "#6b7280";
                const hb = healthBadge[tower.health] || healthBadge.offline;
                return (
                  <CircleMarker
                    key={tower.tower_id}
                    center={[tower.latitude, tower.longitude]}
                    radius={tower.health === "critical" ? 12 : tower.health === "degraded" ? 10 : 8}
                    pathOptions={{
                      color,
                      fillColor: color,
                      fillOpacity: 0.85,
                      weight: 2,
                    }}
                  >
                    <Popup>
                      <div style={{ minWidth: 180, color: "#e2e8f0", background: "#1e293b", margin: -10, padding: 12, borderRadius: 8, fontSize: 12 }}>
                        <div style={{ fontWeight: 600, fontSize: 13, marginBottom: 4 }}>{tower.name}</div>
                        <div style={{ color: "#94a3b8", fontSize: 10, marginBottom: 8 }}>
                          {tower.tower_id} — {tower.region}
                        </div>
                        <div style={{ display: "inline-block", padding: "2px 8px", borderRadius: 4, fontSize: 10, fontWeight: 600, background: color + "30", color }}>
                          {hb.label}
                        </div>
                        <div style={{ marginTop: 8, display: "grid", gridTemplateColumns: "1fr 1fr", gap: 4, fontSize: 11 }}>
                          <span style={{ color: "#94a3b8" }}>Signal</span>
                          <span style={{ textAlign: "right" }}>{tower.signal} dBm</span>
                          <span style={{ color: "#94a3b8" }}>Quality</span>
                          <span style={{ textAlign: "right" }}>{tower.quality}/5</span>
                          <span style={{ color: "#94a3b8" }}>Drop Rate</span>
                          <span style={{ textAlign: "right", color: tower.drop_rate > 5 ? "#ef4444" : undefined }}>{tower.drop_rate}%</span>
                          <span style={{ color: "#94a3b8" }}>Latency</span>
                          <span style={{ textAlign: "right" }}>{tower.latency}ms</span>
                          <span style={{ color: "#94a3b8" }}>Connections</span>
                          <span style={{ textAlign: "right" }}>{tower.active_connections}</span>
                        </div>
                      </div>
                    </Popup>
                  </CircleMarker>
                );
              })}
            </MapContainer>
          </div>
        ) : (
          <Skeleton className="h-[350px] w-full rounded-lg" />
        )}
      </CardContent>
    </Card>
  );
}
