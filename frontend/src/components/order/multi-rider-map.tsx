"use client";

import { useEffect, useMemo, useRef, useState } from "react";

export interface ActiveMapOrder {
  id: string;
  restaurant_name?: string | null;
  delivery_address?: string | null;
  status: string;
  restaurant_lat?: number | null;
  restaurant_lng?: number | null;
  customer_lat?: number | null;
  customer_lng?: number | null;
  estimated_delivery_minutes: number;
  created_at: string;
}

interface CityCluster {
  key: string;
  label: string;
  orders: ActiveMapOrder[];
}

const ROUTE_COLORS = ["#f97316", "#2563eb", "#16a34a", "#a855f7", "#e11d48"];

function extractCityLabel(order: ActiveMapOrder, idx: number): string {
  const addr = (order.delivery_address || "").trim();
  if (addr.includes(",")) {
    const tail = addr.split(",").pop()?.trim();
    if (tail && tail.length >= 3 && tail.length <= 28) return tail;
  }
  if (order.restaurant_name && order.restaurant_name.includes("-")) {
    const afterDash = order.restaurant_name.split("-").pop()?.trim();
    if (afterDash && afterDash.length <= 24) return afterDash.replace(/\s*\(\d+\)\s*$/, "");
  }
  return `Location ${idx + 1}`;
}

function sameCityCluster(a: ActiveMapOrder, b: ActiveMapOrder): boolean {
  const dLat = Math.abs((a.customer_lat ?? 0) - (b.customer_lat ?? 0));
  const dLng = Math.abs((a.customer_lng ?? 0) - (b.customer_lng ?? 0));
  return dLat <= 0.25 && dLng <= 0.25; // ~25 km radius => same city home pin
}

function clusterOrdersByLocation(orders: ActiveMapOrder[]): CityCluster[] {
  const clusters: CityCluster[] = [];
  for (const ord of orders) {
    const match = clusters.find((c) => sameCityCluster(c.orders[0], ord));
    if (match) {
      match.orders.push(ord);
    } else {
      const label = extractCityLabel(ord, clusters.length);
      clusters.push({
        key: `${Math.round((ord.customer_lat ?? 0) * 10)}_${Math.round((ord.customer_lng ?? 0) * 10)}`,
        label,
        orders: [ord],
      });
    }
  }
  return clusters;
}

function computeProgress(order: ActiveMapOrder, nowMs: number): number {
  if (order.status === "PLACED") return 0.04;
  if (order.status === "ACCEPTED") return 0.1;
  if (order.status === "PREPARING") return 0.18;
  const createdMs = new Date(order.created_at).getTime();
  const safeEtaMs = Math.max(5, order.estimated_delivery_minutes || 30) * 60_000;
  if (!Number.isFinite(createdMs)) return 0.45;
  const elapsed = Math.max(0, nowMs - createdMs);
  return Math.min(0.95, Math.max(0.25, elapsed / safeEtaMs));
}

export function MultiRiderMap({
  orders,
  preferredCity,
}: {
  orders: ActiveMapOrder[];
  preferredCity?: string;
}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [ready, setReady] = useState(false);
  const [tick, setTick] = useState(() => Date.now());
  const [selectedClusterKey, setSelectedClusterKey] = useState<string>("");

  const activeOrders = useMemo(
    () =>
      orders.filter(
        (o) =>
          o.status !== "DELIVERED" &&
          o.status !== "CANCELLED" &&
          typeof o.restaurant_lat === "number" &&
          typeof o.restaurant_lng === "number" &&
          typeof o.customer_lat === "number" &&
          typeof o.customer_lng === "number",
      ),
    [orders],
  );

  const clusters = useMemo(() => clusterOrdersByLocation(activeOrders), [activeOrders]);

  const activeCluster = useMemo(() => {
    if (clusters.length === 0) return null;
    if (selectedClusterKey) {
      const found = clusters.find((c) => c.key === selectedClusterKey);
      if (found) return found;
    }
    if (preferredCity) {
      const prefLower = preferredCity.trim().toLowerCase();
      const byCity = clusters.find(
        (c) =>
          c.label.toLowerCase().includes(prefLower) ||
          c.orders.some((o) => (o.delivery_address || "").toLowerCase().includes(prefLower)),
      );
      if (byCity) return byCity;
    }
    return clusters[0];
  }, [clusters, selectedClusterKey, preferredCity]);

  const clusterOrders = activeCluster?.orders ?? [];

  useEffect(() => {
    const t = window.setInterval(() => setTick(Date.now()), 2000);
    return () => window.clearInterval(t);
  }, []);

  useEffect(() => {
    if (typeof window === "undefined") return;
    if ((window as unknown as { L?: unknown }).L) {
      setReady(true);
      return;
    }
    const cssId = "twiggy-leaflet-css";
    if (!document.getElementById(cssId)) {
      const link = document.createElement("link");
      link.id = cssId;
      link.rel = "stylesheet";
      link.href = "https://unpkg.com/leaflet@1.9.4/dist/leaflet.css";
      document.head.appendChild(link);
    }
    const jsId = "twiggy-leaflet-js";
    let script = document.getElementById(jsId) as HTMLScriptElement | null;
    if (!script) {
      script = document.createElement("script");
      script.id = jsId;
      script.src = "https://unpkg.com/leaflet@1.9.4/dist/leaflet.js";
      script.async = true;
      document.head.appendChild(script);
    }
    const onLoad = () => setReady(true);
    script.addEventListener("load", onLoad);
    return () => script?.removeEventListener("load", onLoad);
  }, []);

  useEffect(() => {
    interface LeafletLayer {
      addTo: (target: LeafletMap) => LeafletLayer;
      bindPopup: (content: string) => LeafletLayer;
    }
    interface LeafletMap {
      fitBounds: (bounds: [number, number][], options?: Record<string, unknown>) => void;
      setView: (center: [number, number], zoom: number) => void;
      remove: () => void;
    }
    interface LeafletLib {
      map: (el: HTMLElement, options?: Record<string, unknown>) => LeafletMap;
      tileLayer: (url: string, options?: Record<string, unknown>) => LeafletLayer;
      marker: (latlng: [number, number], options?: Record<string, unknown>) => LeafletLayer;
      divIcon: (options: Record<string, unknown>) => unknown;
      polyline: (latlngs: [number, number][], options?: Record<string, unknown>) => LeafletLayer;
    }
    const L = (window as unknown as { L?: LeafletLib }).L;
    if (!ready || !L || !containerRef.current || clusterOrders.length === 0) return;

    const map = L.map(containerRef.current, { zoomControl: true, scrollWheelZoom: false });
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: "&copy; OpenStreetMap contributors",
    }).addTo(map);

    const bounds: [number, number][] = [];
    const first = clusterOrders[0];
    const homeLat = first.customer_lat as number;
    const homeLng = first.customer_lng as number;
    bounds.push([homeLat, homeLng]);

    L.marker([homeLat, homeLng], {
      icon: L.divIcon({
        html: '<div style="font-size:20px;line-height:20px">🏠</div>',
        className: "",
        iconSize: [24, 24],
        iconAnchor: [12, 12],
      }),
    })
      .addTo(map)
      .bindPopup(`Delivery Pin (${activeCluster?.label ?? "Selected City"})`);

    clusterOrders.forEach((ord, idx) => {
      const rLat = ord.restaurant_lat as number;
      const rLng = ord.restaurant_lng as number;
      const cLat = ord.customer_lat as number;
      const cLng = ord.customer_lng as number;
      const color = ROUTE_COLORS[idx % ROUTE_COLORS.length];
      bounds.push([rLat, rLng], [cLat, cLng]);

      L.polyline(
        [
          [rLat, rLng],
          [cLat, cLng],
        ],
        { color, weight: 3, opacity: 0.75, dashArray: "6 6" },
      ).addTo(map);

      L.marker([rLat, rLng], {
        icon: L.divIcon({
          html: '<div style="font-size:16px;line-height:16px">🍳</div>',
          className: "",
          iconSize: [20, 20],
          iconAnchor: [10, 10],
        }),
      })
        .addTo(map)
        .bindPopup(`${ord.restaurant_name ?? "Kitchen"} (${ord.status.replaceAll("_", " ")})`);

      const ratio = computeProgress(ord, tick);
      const riderLat = rLat + (cLat - rLat) * ratio;
      const riderLng = rLng + (cLng - rLng) * ratio;
      L.marker([riderLat, riderLng], {
        icon: L.divIcon({
          html: '<div style="font-size:18px;line-height:18px">🛵</div>',
          className: "",
          iconSize: [22, 22],
          iconAnchor: [11, 11],
        }),
      })
        .addTo(map)
        .bindPopup(`Rider for ${ord.restaurant_name ?? "Order"}`);
    });

    if (bounds.length > 1) {
      map.fitBounds(bounds, { padding: [32, 32], maxZoom: 14 });
    } else {
      map.setView(bounds[0], 13);
    }

    return () => {
      map.remove();
    };
    // Re-render routes/riders when active cluster, statuses, or animation tick updates.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [
    ready,
    activeCluster?.key,
    clusterOrders.map((o) => `${o.id}:${o.status}`).join("|"),
    Math.floor(tick / 10000),
  ]);

  if (!activeCluster || clusterOrders.length === 0) return null;

  return (
    <div
      className="space-y-2 overflow-hidden rounded-2xl border p-4 shadow-sm"
      style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-extrabold">
            Live Riders in {activeCluster.label} ({clusterOrders.length} active)
          </h2>
          <p className="text-[11px]" style={{ color: "var(--text-muted)" }}>
            Only showing orders near one delivery city at a time. Completed and cancelled orders are hidden.
          </p>
        </div>
        {clusters.length > 1 && (
          <div className="flex flex-wrap gap-1.5 text-[11px] font-bold">
            {clusters.map((c) => {
              const selected = c.key === activeCluster.key;
              return (
                <button
                  key={c.key}
                  type="button"
                  onClick={() => setSelectedClusterKey(c.key)}
                  className="rounded-full border px-3 py-1 transition"
                  style={{
                    backgroundColor: selected ? "var(--brand)" : "var(--bg)",
                    borderColor: selected ? "var(--brand)" : "var(--border)",
                    color: selected ? "#ffffff" : "var(--text)",
                  }}
                >
                  {c.label} ({c.orders.length})
                </button>
              );
            })}
          </div>
        )}
      </div>

      <div className="flex flex-wrap gap-1.5 text-[10px] font-semibold">
        {clusterOrders.map((o, idx) => (
          <span
            key={o.id}
            className="rounded-full px-2 py-0.5 text-white"
            style={{ backgroundColor: ROUTE_COLORS[idx % ROUTE_COLORS.length] }}
          >
            {o.restaurant_name ?? `Order #${idx + 1}`}
          </span>
        ))}
      </div>

      <div ref={containerRef} className="relative z-0 h-64 w-full overflow-hidden rounded-xl bg-zinc-100" />
    </div>
  );
}
