"use client";

import { useEffect, useRef, useState } from "react";

interface LeafletLatLng {
  lat: number;
  lng: number;
}

interface LeafletEvent {
  latlng: LeafletLatLng;
}

interface LeafletLayer {
  addTo: (map: LeafletMap) => LeafletLayer;
  remove: () => void;
  setLatLng: (coords: [number, number]) => void;
  setLatLngs: (coords: [number, number][]) => void;
  bindPopup: (html: string) => LeafletLayer;
}

interface LeafletMap {
  setView: (coords: [number, number], zoom: number) => LeafletMap;
  fitBounds: (bounds: [number, number][], opts?: { padding?: [number, number]; maxZoom?: number }) => void;
  on: (event: string, handler: (e: LeafletEvent) => void) => void;
  remove: () => void;
}

interface LeafletStatic {
  map: (el: HTMLElement, opts?: { zoomControl?: boolean; scrollWheelZoom?: boolean }) => LeafletMap;
  tileLayer: (url: string, opts?: { maxZoom?: number; attribution?: string }) => LeafletLayer;
  polyline: (
    coords: [number, number][],
    opts?: { color?: string; weight?: number; opacity?: number; dashArray?: string },
  ) => LeafletLayer;
  marker: (coords: [number, number], opts?: { icon?: unknown }) => LeafletLayer;
  divIcon: (opts: { html: string; className: string; iconSize: [number, number]; iconAnchor: [number, number] }) => unknown;
}

declare global {
  interface Window {
    L?: LeafletStatic;
  }
}

const LEAFLET_CSS_ID = "twiggy-leaflet-css";
const LEAFLET_JS_ID = "twiggy-leaflet-js";

function loadLeaflet(): Promise<LeafletStatic> {
  if (typeof window === "undefined") {
    return Promise.reject(new Error("Browser only"));
  }
  if (window.L) {
    return Promise.resolve(window.L);
  }
  return new Promise((resolve, reject) => {
    if (!document.getElementById(LEAFLET_CSS_ID)) {
      const link = document.createElement("link");
      link.id = LEAFLET_CSS_ID;
      link.rel = "stylesheet";
      link.href = "https://unpkg.com/leaflet@1.9.4/dist/leaflet.css";
      document.head.appendChild(link);
    }

    const existing = document.getElementById(LEAFLET_JS_ID) as HTMLScriptElement | null;
    if (existing) {
      existing.addEventListener("load", () => {
        if (window.L) resolve(window.L);
        else reject(new Error("Leaflet failed to initialize"));
      });
      existing.addEventListener("error", () => reject(new Error("Leaflet script failed")));
      return;
    }

    const script = document.createElement("script");
    script.id = LEAFLET_JS_ID;
    script.src = "https://unpkg.com/leaflet@1.9.4/dist/leaflet.js";
    script.async = true;
    script.onload = () => {
      if (window.L) resolve(window.L);
      else reject(new Error("Leaflet failed to initialize"));
    };
    script.onerror = () => reject(new Error("Leaflet script failed"));
    document.head.appendChild(script);
  });
}

function interpolateAlongPath(path: [number, number][], ratio: number): {
  point: [number, number];
  splitIdx: number;
} {
  if (path.length === 0) return { point: [25.4358, 81.8463], splitIdx: 0 };
  if (path.length === 1 || ratio <= 0) return { point: path[0], splitIdx: 0 };
  if (ratio >= 1) return { point: path[path.length - 1], splitIdx: path.length - 1 };

  const clamped = Math.max(0, Math.min(1, ratio));
  let totalDist = 0;
  const segLens: number[] = [];
  for (let i = 1; i < path.length; i++) {
    const dLat = path[i][0] - path[i - 1][0];
    const dLng = path[i][1] - path[i - 1][1];
    const seg = Math.hypot(dLat, dLng);
    segLens.push(seg);
    totalDist += seg;
  }

  if (totalDist === 0) return { point: path[0], splitIdx: 0 };

  let target = totalDist * clamped;
  for (let i = 0; i < segLens.length; i++) {
    if (target <= segLens[i] || i === segLens.length - 1) {
      const localT = segLens[i] > 0 ? Math.max(0, Math.min(1, target / segLens[i])) : 0;
      const lat = path[i][0] + (path[i + 1][0] - path[i][0]) * localT;
      const lng = path[i][1] + (path[i + 1][1] - path[i][1]) * localT;
      return { point: [lat, lng], splitIdx: i };
    }
    target -= segLens[i];
  }

  return { point: path[path.length - 1], splitIdx: path.length - 1 };
}

export interface LiveDeliveryMapProps {
  restaurantName: string;
  restaurantLat: number;
  restaurantLng: number;
  customerLabel: string;
  customerLat: number;
  customerLng: number;
  riderRatio: number;
  onCustomerPinMove?: (lat: number, lng: number) => void;
  onRouteMeta?: (meta: { distanceKm: number; durationMins: number; isRealRoad: boolean }) => void;
  onRiderCoords?: (lat: number, lng: number) => void;
  compact?: boolean;
}

export function LiveDeliveryMap({
  restaurantName,
  restaurantLat,
  restaurantLng,
  customerLabel,
  customerLat,
  customerLng,
  riderRatio,
  onCustomerPinMove,
  onRouteMeta,
  onRiderCoords,
  compact = false,
}: LiveDeliveryMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<LeafletMap | null>(null);
  const routeCoordsRef = useRef<[number, number][]>([
    [restaurantLat, restaurantLng],
    [customerLat, customerLng],
  ]);
  const customerMarkerRef = useRef<LeafletLayer | null>(null);
  const riderMarkerRef = useRef<LeafletLayer | null>(null);
  const traveledLineRef = useRef<LeafletLayer | null>(null);
  const remainingLineRef = useRef<LeafletLayer | null>(null);
  const pinMoveCbRef = useRef(onCustomerPinMove);
  const routeMetaCbRef = useRef(onRouteMeta);
  const riderCoordsCbRef = useRef(onRiderCoords);

  const [mapError, setMapError] = useState<string | null>(null);
  const [routeReady, setRouteReady] = useState(false);

  useEffect(() => {
    pinMoveCbRef.current = onCustomerPinMove;
    routeMetaCbRef.current = onRouteMeta;
    riderCoordsCbRef.current = onRiderCoords;
  }, [onCustomerPinMove, onRouteMeta, onRiderCoords]);

  // 1) Initialize real Leaflet map & markers once coordinates change
  useEffect(() => {
    let cancelled = false;

    async function init() {
      if (!containerRef.current) return;
      try {
        const L = await loadLeaflet();
        if (cancelled || !containerRef.current) return;

        // Clean up any previous map instance
        if (mapRef.current) {
          mapRef.current.remove();
          mapRef.current = null;
        }

        const map = L.map(containerRef.current, {
          zoomControl: !compact,
          scrollWheelZoom: !compact,
        });
        L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
          maxZoom: 19,
          attribution: "&copy; OpenStreetMap contributors",
        }).addTo(map);

        const kitchenIcon = L.divIcon({
          html: `<div style="width:32px;height:32px;border-radius:999px;background:#1d5737;border:2.5px solid #fff;display:flex;align-items:center;justify-content:center;font-size:15px;box-shadow:0 2px 8px rgba(0,0,0,0.35);">🍳</div>`,
          className: "",
          iconSize: [32, 32],
          iconAnchor: [16, 16],
        });

        const customerIcon = L.divIcon({
          html: `<div style="width:32px;height:32px;border-radius:999px;background:#b91c1c;border:2.5px solid #fff;display:flex;align-items:center;justify-content:center;font-size:15px;box-shadow:0 2px 8px rgba(0,0,0,0.35);">🏠</div>`,
          className: "",
          iconSize: [32, 32],
          iconAnchor: [16, 16],
        });

        const riderIcon = L.divIcon({
          html: `<div style="width:36px;height:36px;border-radius:999px;background:#18181b;border:3px solid #fbbf24;display:flex;align-items:center;justify-content:center;font-size:16px;box-shadow:0 3px 10px rgba(0,0,0,0.4);">🛵</div>`,
          className: "",
          iconSize: [36, 36],
          iconAnchor: [18, 18],
        });

        L.marker([restaurantLat, restaurantLng], { icon: kitchenIcon })
          .addTo(map)
          .bindPopup(`<strong>${restaurantName}</strong><br/>Kitchen`);

        const custMarker = L.marker([customerLat, customerLng], { icon: customerIcon })
          .addTo(map)
          .bindPopup(`<strong>Your Delivery Pin</strong><br/>${customerLabel}`);
        customerMarkerRef.current = custMarker;

        const fallbackPath: [number, number][] = [
          [restaurantLat, restaurantLng],
          [customerLat, customerLng],
        ];
        routeCoordsRef.current = fallbackPath;

        traveledLineRef.current = L.polyline([fallbackPath[0]], {
          color: "#1BA672",
          weight: 5,
          opacity: 0.95,
        }).addTo(map);

        remainingLineRef.current = L.polyline(fallbackPath, {
          color: "#1d4ed8",
          weight: 4,
          opacity: 0.85,
          dashArray: "8 6",
        }).addTo(map);

        const initial = interpolateAlongPath(fallbackPath, riderRatio);
        riderMarkerRef.current = L.marker(initial.point, { icon: riderIcon })
          .addTo(map)
          .bindPopup("<strong>Delivery Partner</strong>");

        map.fitBounds(
          [
            [restaurantLat, restaurantLng],
            [customerLat, customerLng],
          ],
          { padding: [45, 45], maxZoom: 15 },
        );

        mapRef.current = map;
        setMapError(null);

        // 2) Fetch REAL road route from OSRM public routing server
        try {
          const osrmUrl =
            `https://router.project-osrm.org/route/v1/driving/` +
            `${restaurantLng},${restaurantLat};${customerLng},${customerLat}` +
            `?overview=full&geometries=geojson`;
          const res = await fetch(osrmUrl);
          if (res.ok && !cancelled) {
            const data = (await res.json()) as {
              routes?: Array<{
                distance: number;
                duration: number;
                geometry: { coordinates: [number, number][] };
              }>;
            };
            const first = data.routes?.[0];
            if (first && first.geometry.coordinates.length >= 2) {
              const leafletCoords: [number, number][] = first.geometry.coordinates.map(([lng, lat]) => [
                lat,
                lng,
              ]);
              routeCoordsRef.current = leafletCoords;
              setRouteReady(true);

              const distKm = Number((first.distance / 1000).toFixed(2));
              const durMins = Math.max(1, Math.round(first.duration / 60));
              routeMetaCbRef.current?.({
                distanceKm: distKm,
                durationMins: durMins,
                isRealRoad: true,
              });

              map.fitBounds(leafletCoords, { padding: [40, 40], maxZoom: 16 });
            }
          }
        } catch {
          // Graceful straight-line fallback already plotted
          setRouteReady(true);
        }
      } catch (err) {
        if (!cancelled) {
          setMapError(err instanceof Error ? err.message : "Could not load interactive map");
        }
      }
    }

    void init();

    return () => {
      cancelled = true;
      if (mapRef.current) {
        mapRef.current.remove();
        mapRef.current = null;
      }
    };
    // Re-init map and re-fetch real road route whenever kitchen or customer pin changes
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [restaurantLat, restaurantLng, customerLat, customerLng, restaurantName, customerLabel]);

  // 3) Smoothly move delivery partner marker & update traveled/remaining polyline
  useEffect(() => {
    const path = routeCoordsRef.current;
    if (!riderMarkerRef.current || !traveledLineRef.current || !remainingLineRef.current) return;

    const { point, splitIdx } = interpolateAlongPath(path, riderRatio);
    riderMarkerRef.current.setLatLng(point);
    traveledLineRef.current.setLatLngs([...path.slice(0, splitIdx + 1), point]);
    remainingLineRef.current.setLatLngs([point, ...path.slice(splitIdx + 1)]);
    riderCoordsCbRef.current?.(point[0], point[1]);
  }, [riderRatio, routeReady]);

  if (mapError) {
    return (
      <div
        className={`flex items-center justify-center rounded-2xl border p-4 text-center text-xs ${
          compact ? "h-32" : "h-72"
        }`}
        style={{ backgroundColor: "var(--surface-muted)", borderColor: "var(--border)", color: "var(--text-muted)" }}
      >
        Real map unavailable right now ({mapError}). Check internet connection.
      </div>
    );
  }

  return (
    <div className={compact ? "" : "space-y-1.5"}>
      <div
        ref={containerRef}
        className={`relative isolate z-0 w-full overflow-hidden border ${
          compact ? "pointer-events-none h-36 rounded-xl" : "h-80 rounded-2xl"
        }`}
        style={{ borderColor: "var(--border)" }}
      />
      {!compact && (
        <p className="text-[11px]" style={{ color: "var(--text-muted)" }}>
          Live OpenStreetMap road route. Drag or zoom the map to inspect the route (your delivery pin stays locked).
        </p>
      )}
    </div>
  );
}
