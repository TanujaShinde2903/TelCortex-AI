"use client";

import { useEffect } from "react";
import { useMap } from "react-leaflet";
import L from "leaflet";

interface FitBoundsProps {
  points: Array<[number, number]>;
}

export default function FitBounds({ points }: FitBoundsProps) {
  const map = useMap();

  useEffect(() => {
    if (!map || points.length === 0) return;
    const valid = points.filter(
      ([lat, lng]) =>
        Number.isFinite(lat) && Number.isFinite(lng) && (lat !== 0 || lng !== 0)
    );
    if (valid.length === 0) return;

    const bounds = L.latLngBounds(valid.map(([lat, lng]) => L.latLng(lat, lng)));
    map.fitBounds(bounds, { padding: [40, 40], maxZoom: 11 });
  }, [map, points]);

  return null;
}
