"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import { LiveDeliveryMap } from "@/components/order/live-delivery-map";
import { RefundTimeline } from "@/components/order/refund-timeline";
import { API_BASE_URL, ApiError, apiRequest, formatINR, getStoredToken } from "@/lib/api-client";

const CANCELLABLE_STATUSES = new Set(["PLACED", "ACCEPTED", "PREPARING"]);

function formatStatusLabel(status: string): string {
  return status
    .toLowerCase()
    .split("_")
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
    .join(" ");
}

interface OrderDetail {
  id: string;
  restaurant_id: string;
  restaurant_name: string | null;
  status: string;
  subtotal_paise: number;
  delivery_fee_paise: number;
  tax_paise: number;
  total_paise: number;
  estimated_delivery_minutes: number;
  estimated_delivery_at: string | null;
  restaurant_lat: number | null;
  restaurant_lng: number | null;
  customer_lat: number | null;
  customer_lng: number | null;
  distance_km: number | null;
  delivery_address: string | null;
  events: { from_status: string | null; to_status: string; source: string; created_at: string }[];
  items: { id: string; dish_name: string; quantity: number; line_total_paise: number }[];
  created_at: string;
}

const LIFECYCLE_STEPS = [
  "PLACED",
  "ACCEPTED",
  "PREPARING",
  "OUT_FOR_DELIVERY",
  "DELIVERED",
] as const;

const TERMINAL_STATUSES = new Set(["DELIVERED", "CANCELLED"]);

// Exact mirror of worker/src/twiggy_worker/simulators/order_status_simulator.py
function computeExpressScheduleSeconds(estimatedMinutes: number): {
  acceptSec: number;
  startPrepSec: number;
  prepDoneSec: number;
  deliverySec: number;
  totalSec: number;
} {
  const safeEta = Math.max(5, estimatedMinutes);
  const acceptSec = Math.min(60, Math.max(30, safeEta * 1.25));
  const startPrepSec = Math.min(35, Math.max(20, safeEta * 0.8));
  const prepDoneSec = Math.min(120, Math.max(60, safeEta * 2.5));
  const deliverySec = Math.min(600, Math.max(120, safeEta * 15));
  return {
    acceptSec,
    startPrepSec,
    prepDoneSec,
    deliverySec,
    totalSec: acceptSec + startPrepSec + prepDoneSec + deliverySec,
  };
}

function formatCountdown(remainingSeconds: number): string {
  if (remainingSeconds <= 0) {
    return "00:00";
  }
  const mins = Math.floor(remainingSeconds / 60);
  const secs = remainingSeconds % 60;
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}

export default function OrderDetailPage() {
  const params = useParams<{ orderId: string }>();
  const [order, setOrder] = useState<OrderDetail | null>(null);
  const [nowMs, setNowMs] = useState(() => Date.now());
  const [customPinLabel, setCustomPinLabel] = useState("");
  const [customPin, setCustomPin] = useState<{ lat: number; lng: number } | null>(null);
  const [roadMeta, setRoadMeta] = useState<{
    distanceKm: number;
    durationMins: number;
    isRealRoad: boolean;
  } | null>(null);
  const [riderCoords, setRiderCoords] = useState<{ lat: number; lng: number } | null>(null);
  const [requiresAuth, setRequiresAuth] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const [error, setError] = useState("");

  const fetchOrder = useCallback(async () => {
    if (!params?.orderId) return;
    if (!getStoredToken()) {
      setRequiresAuth(true);
      return;
    }
    setRequiresAuth(false);
    try {
      const data = await apiRequest<OrderDetail>(`/api/v1/orders/${params.orderId}`);
      setOrder(data);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        setRequiresAuth(true);
      } else {
        setError(err instanceof Error ? err.message : "Could not load order.");
      }
    }
  }, [params?.orderId]);

  useEffect(() => {
    void fetchOrder();
  }, [fetchOrder]);

  // Prefer SSE order stream while active, with controlled 10s fallback polling on error.
  useEffect(() => {
    if (!order || TERMINAL_STATUSES.has(order.status)) {
      return;
    }
    const token = getStoredToken();
    if (!token) return;

    let closed = false;
    let fallbackTimer: number | null = null;
    const startFallback = () => {
      if (fallbackTimer !== null || closed) return;
      fallbackTimer = window.setInterval(() => {
        if (!getStoredToken()) return;
        void fetchOrder();
      }, 10000);
    };

    const controller = new AbortController();
    void (async () => {
      try {
        const res = await fetch(`${API_BASE_URL}/api/v1/orders/stream`, {
          headers: { Authorization: `Bearer ${token}` },
          signal: controller.signal,
        });
        if (!res.ok || !res.body) {
          startFallback();
          return;
        }
        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";
        while (!closed) {
          const { done, value } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });
          const frames = buffer.split("\n\n");
          buffer = frames.pop() ?? "";
          for (const frame of frames) {
            if (frame.includes("data:") && frame.includes(order.id)) {
              void fetchOrder();
            }
          }
        }
      } catch {
        if (!controller.signal.aborted) {
          startFallback();
        }
      }
    })();

    return () => {
      closed = true;
      controller.abort();
      if (fallbackTimer !== null) {
        window.clearInterval(fallbackTimer);
      }
    };
  }, [order, fetchOrder]);

  async function handleCancelOrder() {
    if (!order || cancelling) return;
    if (!window.confirm("Are you sure you want to cancel this order?")) return;
    setCancelling(true);
    setError("");
    try {
      await apiRequest(`/api/v1/orders/${order.id}/cancel`, {
        method: "POST",
        body: JSON.stringify({ reason: "Cancelled by user" }),
      });
      await fetchOrder();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not cancel order.");
    } finally {
      setCancelling(false);
    }
  }

  // Smooth 1s client-side tick for countdown and moving rider pin along real road route
  useEffect(() => {
    if (!order || TERMINAL_STATUSES.has(order.status)) {
      return;
    }
    const ticker = setInterval(() => setNowMs(Date.now()), 1000);
    return () => clearInterval(ticker);
  }, [order]);

  const schedule = useMemo(() => {
    if (!order) return null;
    return computeExpressScheduleSeconds(order.estimated_delivery_minutes);
  }, [order]);

  const riderRatio = useMemo(() => {
    if (!order || !schedule) return 0;
    if (order.status === "DELIVERED") return 1.0;
    if (order.status !== "OUT_FOR_DELIVERY") return 0.0;

    const dispatchEvent = order.events.find((e) => e.to_status === "OUT_FOR_DELIVERY");
    const dispatchMs = dispatchEvent
      ? new Date(dispatchEvent.created_at).getTime()
      : new Date(order.created_at).getTime();
    const travelDurationMs = Math.max(30_000, schedule.deliverySec * 1000);
    const elapsedMs = Math.max(0, nowMs - dispatchMs);
    return Math.min(0.98, Math.max(0.03, elapsedMs / travelDurationMs));
  }, [order, schedule, nowMs]);

  const handleCustomerPinMove = useCallback((lat: number, lng: number) => {
    setCustomPin({ lat, lng });
  }, []);

  const handleRouteMeta = useCallback(
    (meta: { distanceKm: number; durationMins: number; isRealRoad: boolean }) => {
      setRoadMeta(meta);
    },
    [],
  );

  const handleRiderCoords = useCallback((lat: number, lng: number) => {
    setRiderCoords({ lat, lng });
  }, []);

  if (requiresAuth) {
    return (
      <div
        className="mx-auto max-w-lg space-y-4 rounded-2xl border p-8 text-center"
        style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
      >
        <h1 className="text-xl font-bold">Order Tracking</h1>
        <p className="text-sm" style={{ color: "var(--text-muted)" }}>
          Please sign in to view and track this order.
        </p>
        <Link
          href="/login"
          className="inline-block rounded-xl px-5 py-2.5 text-sm font-semibold text-white"
          style={{ backgroundColor: "var(--brand)" }}
        >
          Sign In
        </Link>
      </div>
    );
  }

  if (error) {
    return (
      <div
        className="mx-auto max-w-4xl rounded-xl px-4 py-3 text-sm"
        style={{ backgroundColor: "var(--danger-soft)", color: "var(--danger)" }}
      >
        {error}
      </div>
    );
  }

  if (!order || !schedule) {
    return <div className="mx-auto max-w-4xl skeleton h-64 w-full rounded-2xl" />;
  }

  const activeIdx = LIFECYCLE_STEPS.indexOf(
    order.status as (typeof LIFECYCLE_STEPS)[number],
  );

  const createdMs = new Date(order.created_at).getTime();
  const safeEtaMins = Math.max(5, Number(order.estimated_delivery_minutes ?? 30));
  const targetMs = createdMs + safeEtaMins * 60_000;
  const remainingSeconds = Math.max(0, Math.floor((targetMs - nowMs) / 1000));

  const effectiveCustomerLat = customPin?.lat ?? order.customer_lat;
  const effectiveCustomerLng = customPin?.lng ?? order.customer_lng;
  const totalDistanceKm = roadMeta?.distanceKm ?? order.distance_km;
  const remainingKm =
    totalDistanceKm !== null ? Math.max(0, totalDistanceKm * (1.0 - riderRatio)) : null;

  const isTerminal = TERMINAL_STATUSES.has(order.status);

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight">
            {isTerminal ? "Order Summary" : "Live Order Tracking"}
          </h1>
          <p className="font-mono text-xs" style={{ color: "var(--text-muted)" }}>
            Order #{order.id.slice(0, 8)} · {order.restaurant_name ?? "Selected Kitchen"}
          </p>
        </div>
        <div className="flex items-center gap-3">
          {CANCELLABLE_STATUSES.has(order.status) && (
            <button
              type="button"
              disabled={cancelling}
              onClick={() => void handleCancelOrder()}
              className="rounded-xl border px-3.5 py-1.5 text-xs font-bold transition hover:opacity-85 disabled:opacity-50"
              style={{ borderColor: "var(--danger)", color: "var(--danger)" }}
            >
              {cancelling ? "Cancelling..." : "Cancel Order"}
            </button>
          )}
          <Link href="/orders" className="text-sm font-semibold underline" style={{ color: "var(--brand)" }}>
            All orders
          </Link>
        </div>
      </div>

      {/* Live Countdown + 5-Step Progress Card */}
      <section
        className="space-y-4 rounded-2xl border p-6 shadow-sm"
        style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
      >
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <div className="text-xs font-bold uppercase tracking-wide" style={{ color: "var(--text-muted)" }}>
              {order.status === "DELIVERED"
                ? "Order Delivered"
                : order.status === "CANCELLED"
                  ? "Order Cancelled"
                  : "Estimated Delivery Time"}
            </div>
            <div className="tabular text-2xl font-extrabold" style={{ color: "var(--brand)" }}>
              {order.status === "DELIVERED"
                ? "Delivered! Enjoy your meal"
                : order.status === "CANCELLED"
                  ? "Cancelled"
                  : `${formatCountdown(remainingSeconds)} remaining`}
            </div>
          </div>

          <span
            className="rounded-full px-3.5 py-1.5 text-xs font-bold"
            style={{
              backgroundColor:
                order.status === "CANCELLED" ? "var(--danger-soft)" : "var(--brand-soft)",
              color: order.status === "CANCELLED" ? "var(--danger)" : "var(--brand)",
            }}
          >
            {order.status.replaceAll("_", " ")}
          </span>
        </div>

        {order.status !== "CANCELLED" && (
          <div className="grid grid-cols-5 gap-2 pt-2">
            {LIFECYCLE_STEPS.map((step, idx) => {
              const reached = activeIdx >= idx;
              return (
                <div key={step} className="space-y-1.5 text-center">
                  <div
                    className="h-2.5 rounded-full transition-all"
                    style={{
                      backgroundColor: reached ? "#1BA672" : "var(--surface-muted)",
                    }}
                  />
                  <div
                    className="text-[10px] font-bold tracking-tight sm:text-xs"
                    style={{ color: reached ? "var(--text)" : "var(--text-muted)" }}
                  >
                    {step.replaceAll("_", " ")}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </section>

      <div className="grid gap-6 lg:grid-cols-12">
        {/* Left: Real Interactive OpenStreetMap + OSRM Road Route */}
        <section
          className="space-y-4 rounded-2xl border p-6 shadow-sm lg:col-span-7"
          style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-bold">
                {order.status === "DELIVERED"
                  ? "Delivery Completed"
                  : order.status === "CANCELLED"
                    ? "Order Cancelled"
                    : "Simulated Delivery Route Map"}
              </h2>
              <p className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                {isTerminal
                  ? "Live rider route tracking is closed for completed and cancelled orders."
                  : "Simulated route preview based on restaurant and delivery coordinates."}
              </p>
            </div>
            {!isTerminal && remainingKm !== null && totalDistanceKm !== null && (
              <span
                className="tabular rounded-full px-3 py-1 text-xs font-bold"
                style={{ backgroundColor: "var(--brand-soft)", color: "var(--brand)" }}
              >
                {remainingKm.toFixed(2)} km remaining (of {totalDistanceKm.toFixed(2)} km{roadMeta?.isRealRoad ? " road" : ""})
              </span>
            )}
          </div>

          {isTerminal ? (
            <div
              className="flex flex-col items-center justify-center gap-3 rounded-2xl border p-8 text-center"
              style={{
                backgroundColor: "var(--bg)",
                borderColor: order.status === "CANCELLED" ? "var(--danger)" : "#1BA672",
              }}
            >
              <div
                className="flex h-12 w-12 items-center justify-center rounded-full text-xl font-bold text-white"
                style={{
                  backgroundColor: order.status === "CANCELLED" ? "var(--danger)" : "#1BA672",
                }}
              >
                {order.status === "CANCELLED" ? "✕" : "✓"}
              </div>
              <div className="text-base font-extrabold">
                {order.status === "CANCELLED"
                  ? "This order was cancelled"
                  : "Order delivered successfully!"}
              </div>
              <p className="max-w-sm text-xs" style={{ color: "var(--text-muted)" }}>
                {order.status === "CANCELLED"
                  ? "Live tracking and rider route have been cleared. Any eligible refund follows our Refund & Cancellation Policy."
                  : `Delivered from ${order.restaurant_name ?? "the restaurant"} to ${order.delivery_address || "your saved address"}. Enjoy your meal!`}
              </p>
              <div className="flex flex-wrap items-center justify-center gap-2 pt-1">
                <Link
                  href="/"
                  className="rounded-xl px-4 py-2 text-xs font-bold text-white"
                  style={{ backgroundColor: "var(--brand)" }}
                >
                  Browse Restaurants
                </Link>
                <Link
                  href={`/support?order_id=${order.id}`}
                  className="rounded-xl border px-4 py-2 text-xs font-semibold"
                  style={{ borderColor: "var(--border)" }}
                >
                  Need Help?
                </Link>
                {order.status === "CANCELLED" && (
                  <Link
                    href="/legal/refund"
                    className="rounded-xl border px-4 py-2 text-xs font-semibold"
                    style={{ borderColor: "var(--border)" }}
                  >
                    Refund Policy
                  </Link>
                )}
              </div>
              {order.status === "CANCELLED" && <RefundTimeline orderId={order.id} />}
            </div>
          ) : (
            order.restaurant_lat !== null &&
            order.restaurant_lng !== null &&
            effectiveCustomerLat !== null &&
            effectiveCustomerLng !== null && (
              <LiveDeliveryMap
                restaurantName={order.restaurant_name ?? "Kitchen"}
                restaurantLat={order.restaurant_lat}
                restaurantLng={order.restaurant_lng}
                customerLabel={customPinLabel.trim() || order.delivery_address || "Your Delivery Pin"}
                customerLat={effectiveCustomerLat}
                customerLng={effectiveCustomerLng}
                riderRatio={riderRatio}
                onCustomerPinMove={handleCustomerPinMove}
                onRouteMeta={handleRouteMeta}
                onRiderCoords={handleRiderCoords}
              />
            )
          )}

          {!isTerminal && (
            <div
              className="flex flex-wrap items-center justify-between gap-2 rounded-xl border p-3.5 text-xs"
              style={{ backgroundColor: "var(--surface-muted)", borderColor: "var(--border)" }}
            >
              <div>
                <div className="font-bold">
                  {order.status === "OUT_FOR_DELIVERY"
                    ? "🛵 Partner is riding along the live road route"
                    : "⏳ Partner waiting at kitchen for pickup"}
                </div>
              <div className="mt-0.5" style={{ color: "var(--text-muted)" }}>
                {order.restaurant_name ?? "Kitchen"} →{" "}
                {customPinLabel.trim() || order.delivery_address || "Your Pin"}
                {customPin ? " (Custom map pin)" : ""}
              </div>
            </div>
            {(riderCoords || (order.restaurant_lat !== null && order.restaurant_lng !== null)) && (
              <span className="tabular font-mono text-[11px]" style={{ color: "var(--text-muted)" }}>
                {(riderCoords?.lat ?? order.restaurant_lat ?? 0).toFixed(4)},{" "}
                {(riderCoords?.lng ?? order.restaurant_lng ?? 0).toFixed(4)}
              </span>
            )}
            </div>
          )}

          {!isTerminal && (
            <div className="flex flex-wrap items-end gap-2">
              <div className="min-w-[200px] flex-1">
                <label htmlFor="track-pin-note" className="mb-1 block text-xs font-semibold uppercase tracking-wide">
                  Display Landmark / Pin Label (Local Only)
                </label>
                <input
                  id="track-pin-note"
                  type="text"
                  value={customPinLabel}
                  onChange={(e) => setCustomPinLabel(e.target.value)}
                  placeholder="e.g. Naini, Civil Lines, Georgetown"
                  className="w-full rounded-xl border px-3.5 py-2 text-xs"
                  style={{ borderColor: "var(--border)", backgroundColor: "var(--bg)" }}
                />
              </div>
              {customPin && (
                <button
                  type="button"
                  onClick={() => setCustomPin(null)}
                  className="rounded-xl border px-3 py-2 text-xs font-semibold transition hover:opacity-80"
                  style={{ borderColor: "var(--border)", color: "var(--text-muted)" }}
                >
                  Reset pin
                </button>
              )}
            </div>
          )}
        </section>

        {/* Right: Items, Bill & Status Timeline */}
        <section
          className="space-y-4 rounded-2xl border p-6 shadow-sm lg:col-span-5"
          style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
        >
          <h2 className="text-base font-bold">Items &amp; Bill</h2>
          <ul className="tabular space-y-1.5 text-sm">
            {order.items.map((item) => (
              <li key={item.id} className="flex justify-between">
                <span>
                  {item.quantity}x {item.dish_name}
                </span>
                <span className="font-semibold">{formatINR(item.line_total_paise)}</span>
              </li>
            ))}
          </ul>

          <div className="tabular space-y-1 border-t pt-3 text-xs" style={{ borderColor: "var(--border)" }}>
            <div className="flex justify-between">
              <span style={{ color: "var(--text-muted)" }}>Delivery Fee</span>
              <span>{formatINR(order.delivery_fee_paise)}</span>
            </div>
            <div className="flex justify-between">
              <span style={{ color: "var(--text-muted)" }}>GST (5%)</span>
              <span>{formatINR(order.tax_paise)}</span>
            </div>
            <div className="flex justify-between pt-2 text-base font-extrabold">
              <span>Total Amount</span>
              <span>{formatINR(order.total_paise)}</span>
            </div>
          </div>

          <div className="space-y-2 border-t pt-4" style={{ borderColor: "var(--border)" }}>
            <h3 className="text-xs font-bold uppercase tracking-wide" style={{ color: "var(--text-muted)" }}>
              {isTerminal ? "Status History" : "Status History (Live)"}
            </h3>
            {order.events.map((ev, idx) => (
              <div key={idx} className="flex justify-between text-xs">
                <span className="font-semibold">{formatStatusLabel(ev.to_status)}</span>
                <span style={{ color: "var(--text-muted)" }}>
                  {new Date(ev.created_at).toLocaleString()}
                </span>
              </div>
            ))}
          </div>
        </section>
      </div>
    </div>
  );
}
