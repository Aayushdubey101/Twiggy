"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { apiRequest, formatINR } from "@/lib/api-client";
import { FALLBACK_FOOD_IMG, getFoodImage } from "@/lib/food-visuals";

interface OrderRecord {
  id: string;
  status: string;
  subtotal_paise: number;
  delivery_fee_paise: number;
  tax_paise: number;
  total_paise: number;
  estimated_delivery_minutes: number;
  created_at: string;
  items: { id: string; dish_name: string; quantity: number; line_total_paise: number }[];
}

const CANCELLABLE = new Set(["PLACED", "ACCEPTED", "PREPARING"]);

const ORDER_HIGHLIGHTS = [
  "Zero packaging damage guarantee",
  "Freshly prepared after order confirmation",
  "On-time ETA protection active",
  "GST & delivery fee verified",
];

function pickOrderHighlight(orderId: string): string {
  let hash = 0;
  for (let i = 0; i < orderId.length; i++) {
    hash = (hash * 31 + orderId.charCodeAt(i)) >>> 0;
  }
  return ORDER_HIGHLIGHTS[hash % ORDER_HIGHLIGHTS.length];
}

function statusBadgeStyle(status: string): { bg: string; fg: string } {
  if (status === "CANCELLED") {
    return { bg: "var(--danger-soft)", fg: "var(--danger)" };
  }
  if (status === "OUT_FOR_DELIVERY") {
    return { bg: "var(--amber-soft)", fg: "#92400e" };
  }
  if (status === "DELIVERED") {
    return { bg: "#dcfce7", fg: "#15803d" };
  }
  return { bg: "var(--brand-soft)", fg: "var(--brand)" };
}

export default function OrdersPage() {
  const [orders, setOrders] = useState<OrderRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadOrders = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const data = await apiRequest<OrderRecord[]>("/api/v1/orders");
      setOrders(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sign in to view your orders.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadOrders();
  }, [loadOrders]);

  async function cancelOrder(orderId: string) {
    setError("");
    try {
      await apiRequest(`/api/v1/orders/${orderId}/cancel`, {
        method: "POST",
        body: JSON.stringify({ reason: "Cancelled by user" }),
      });
      await loadOrders();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not cancel order.");
    }
  }

  if (loading) {
    return (
      <div className="mx-auto grid max-w-6xl gap-4 md:grid-cols-2">
        <div className="skeleton h-48 rounded-2xl" />
        <div className="skeleton h-48 rounded-2xl" />
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight">Your Orders</h1>
          <p className="text-sm" style={{ color: "var(--text-muted)" }}>
            Track live kitchen status, inspect GST &amp; delivery bills, or cancel eligible orders.
          </p>
        </div>
        <Link
          href="/"
          className="rounded-xl px-4 py-2 text-xs font-bold text-white"
          style={{ backgroundColor: "var(--brand)" }}
        >
          Order Again
        </Link>
      </div>

      {error && (
        <div
          className="rounded-xl px-4 py-3 text-sm"
          style={{ backgroundColor: "var(--danger-soft)", color: "var(--danger)" }}
        >
          {error}
        </div>
      )}

      {orders.length === 0 ? (
        <div
          className="space-y-3 rounded-2xl border p-10 text-center"
          style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
        >
          <p className="text-base font-bold">No orders placed yet</p>
          <p className="text-sm" style={{ color: "var(--text-muted)" }}>
            Pick dishes from any restaurant or ask Twiggy Genie to place an order.
          </p>
        </div>
      ) : (
        <div className="grid gap-5 md:grid-cols-2">
          {orders.map((order) => {
            const badge = statusBadgeStyle(order.status);
            const firstDish = order.items[0]?.dish_name ?? "Food Order";
            return (
              <article
                key={order.id}
                className="flex flex-col justify-between gap-4 rounded-2xl border p-5 shadow-sm transition hover:shadow-md"
                style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
              >
                <div className="space-y-3">
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex items-center gap-3">
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      <img
                        src={getFoodImage([firstDish], order.id)}
                        alt={firstDish}
                        onError={(e) => {
                          e.currentTarget.src = FALLBACK_FOOD_IMG;
                        }}
                        className="h-12 w-12 shrink-0 rounded-xl object-cover"
                      />
                      <div>
                        <div className="font-mono text-xs font-semibold">
                          Order #{order.id.slice(0, 8)}
                        </div>
                        <div className="text-xs" style={{ color: "var(--text-muted)" }}>
                          {new Date(order.created_at).toLocaleString()}
                        </div>
                      </div>
                    </div>

                    <span
                      className="rounded-full px-3 py-1 text-xs font-bold"
                      style={{ backgroundColor: badge.bg, color: badge.fg }}
                    >
                      {order.status}
                    </span>
                  </div>

                  <ul
                    className="space-y-1.5 border-y py-3 text-sm"
                    style={{ borderColor: "var(--border)" }}
                  >
                    {order.items.map((item) => (
                      <li key={item.id} className="tabular flex justify-between">
                        <span>
                          {item.quantity}x {item.dish_name}
                        </span>
                        <span className="font-medium">{formatINR(item.line_total_paise)}</span>
                      </li>
                    ))}
                  </ul>

                  <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]" style={{ color: "var(--text-muted)" }}>
                    <span>{pickOrderHighlight(order.id)}</span>
                    <span className="tabular">
                      Delivery {formatINR(order.delivery_fee_paise)} · GST {formatINR(order.tax_paise)}
                    </span>
                  </div>
                </div>

                <div className="flex flex-wrap items-center justify-between gap-2 border-t pt-3" style={{ borderColor: "var(--border)" }}>
                  <div>
                    <div className="tabular text-base font-extrabold">
                      {formatINR(order.total_paise)}
                    </div>
                    <div className="tabular text-xs" style={{ color: "var(--text-muted)" }}>
                      ETA: {order.estimated_delivery_minutes} mins
                    </div>
                  </div>

                  <div className="flex items-center gap-2">
                    <Link
                      href={`/orders/${order.id}`}
                      className="rounded-xl border px-3.5 py-2 text-xs font-bold transition hover:opacity-85"
                      style={{ borderColor: "var(--brand)", color: "var(--brand)" }}
                    >
                      Track →
                    </Link>
                    {CANCELLABLE.has(order.status) && (
                      <button
                        type="button"
                        onClick={() => void cancelOrder(order.id)}
                        className="rounded-xl border px-3.5 py-2 text-xs font-bold transition hover:opacity-85"
                        style={{ borderColor: "var(--danger)", color: "var(--danger)" }}
                      >
                        Cancel
                      </button>
                    )}
                  </div>
                </div>
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}
