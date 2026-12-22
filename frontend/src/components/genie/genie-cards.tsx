"use client";

import Link from "next/link";
import { LiveDeliveryMap } from "@/components/order/live-delivery-map";
import { formatINR } from "@/lib/api-client";
import type { GenieCard } from "@/types/restaurant.types";

interface GenieCardsListProps {
  messageId: string;
  cards: GenieCard[];
  onQuickAdd: (menuItemId: string, dishName: string) => void;
  onConfirmOrder: (confirmationId: string) => void;
  onNavigate?: () => void;
}

function toFiniteCoord(val: unknown): number | null {
  if (typeof val === "number" && Number.isFinite(val)) return val;
  if (typeof val === "string" && val.trim() !== "") {
    const parsed = Number(val);
    if (Number.isFinite(parsed)) return parsed;
  }
  return null;
}

// Mirrors worker/src/twiggy_worker/simulators/order_status_simulator.py and /orders/[orderId]
function computeSyncedEtaMins(data: Record<string, unknown>, status: string): number {
  const safeEta = Math.max(5, Number(data.estimated_delivery_minutes ?? 30));
  if (status === "DELIVERED" || status === "CANCELLED") return 0;
  const createdRaw = typeof data.created_at === "string" ? data.created_at : null;
  if (!createdRaw) return safeEta;
  const createdMs = new Date(createdRaw).getTime();
  if (!Number.isFinite(createdMs)) return safeEta;
  const acceptSec = Math.min(60, Math.max(30, safeEta * 1.25));
  const startPrepSec = Math.min(35, Math.max(20, safeEta * 0.8));
  const prepDoneSec = Math.min(120, Math.max(60, safeEta * 2.5));
  const deliverySec = Math.min(600, Math.max(120, safeEta * 15));
  const totalSec = acceptSec + startPrepSec + prepDoneSec + deliverySec;
  const remainingSec = Math.max(0, Math.floor((createdMs + totalSec * 1000 - Date.now()) / 1000));
  return Math.max(1, Math.ceil(remainingSec / 60));
}

export function GenieCardsList({
  messageId,
  cards,
  onQuickAdd,
  onConfirmOrder,
  onNavigate,
}: GenieCardsListProps) {
  if (!cards || cards.length === 0) return null;

  return (
    <div className="flex w-full max-w-[95%] flex-col gap-1.5">
      {cards.map((card, cIdx) => {
        const d = card.data;

        if (card.card_type === "restaurant") {
          const rid = String(d.id ?? "");
          const rating = Number(d.rating ?? 0);
          return (
            <div
              key={`${messageId}-c-${cIdx}`}
              className="flex items-center justify-between gap-2 rounded-xl border p-2.5 text-xs"
              style={{
                backgroundColor: "var(--surface)",
                borderColor: "var(--border)",
              }}
            >
              <div className="min-w-0">
                <div className="flex items-center gap-1.5">
                  <span className="truncate font-bold">{String(d.name ?? "")}</span>
                  {Boolean(d.is_veg_only) && (
                    <span
                      className="shrink-0 rounded px-1 py-0.5 text-[9px] font-bold"
                      style={{
                        backgroundColor: "#e6f7ef",
                        color: "#1BA672",
                      }}
                    >
                      VEG
                    </span>
                  )}
                </div>
                <div
                  className="truncate text-[10px]"
                  style={{ color: "var(--text-muted)" }}
                >
                  ★ {rating > 0 ? rating.toFixed(1) : "Unrated"} ·{" "}
                  {String(d.estimated_delivery_minutes ?? 25)} mins ·{" "}
                  {String(d.area ?? d.city ?? "")}
                </div>
              </div>
              {rid && (
                <Link
                  href={`/restaurants/${rid}`}
                  onClick={onNavigate}
                  className="shrink-0 rounded-lg px-2.5 py-1 text-[10px] font-bold text-white"
                  style={{ backgroundColor: "var(--brand)" }}
                >
                  Menu →
                </Link>
              )}
            </div>
          );
        }

        if (card.card_type === "dish") {
          const mid = String(d.menu_item_id ?? "");
          const dishName = String(d.dish_name ?? "Dish");
          return (
            <div
              key={`${messageId}-c-${cIdx}`}
              className="flex items-center justify-between gap-2 rounded-xl border p-2.5 text-xs"
              style={{
                backgroundColor: "var(--surface)",
                borderColor: "var(--border)",
              }}
            >
              <div className="min-w-0">
                <div className="truncate font-bold">{dishName}</div>
                <div
                  className="truncate text-[10px]"
                  style={{ color: "var(--text-muted)" }}
                >
                  {String(d.restaurant_name ?? "")} ·{" "}
                  {formatINR(Number(d.price_paise ?? 0))}
                </div>
              </div>
              {mid && (
                <button
                  type="button"
                  onClick={() => onQuickAdd(mid, dishName)}
                  className="shrink-0 rounded-lg border bg-white px-2.5 py-1 text-[10px] font-extrabold uppercase"
                  style={{ borderColor: "var(--border)", color: "#1BA672" }}
                >
                  ADD
                </button>
              )}
            </div>
          );
        }

        if (card.card_type === "order_preview") {
          const confId = String(d.confirmation_id ?? "");
          return (
            <div
              key={`${messageId}-c-${cIdx}`}
              className="space-y-1.5 rounded-xl border p-2.5 text-xs"
              style={{
                backgroundColor: "var(--surface)",
                borderColor: "var(--brand)",
              }}
            >
              <div className="font-bold">
                Order Preview · {String(d.restaurant_name ?? "")}
              </div>
              <div className="tabular text-[11px]">
                Total: <strong>{formatINR(Number(d.total_paise ?? 0))}</strong>{" "}
                (incl. delivery &amp; GST)
              </div>
              {confId && (
                <button
                  type="button"
                  onClick={() => onConfirmOrder(confId)}
                  className="w-full rounded-lg py-1.5 text-[11px] font-bold text-white"
                  style={{ backgroundColor: "#1BA672" }}
                >
                  Confirm &amp; Place Order
                </button>
              )}
            </div>
          );
        }

        if (card.card_type === "order_status") {
          const oid = String(d.id ?? "");
          const status = String(d.status ?? "PLACED").toUpperCase();
          const restaurantLat = toFiniteCoord(d.restaurant_lat);
          const restaurantLng = toFiniteCoord(d.restaurant_lng);
          const customerLat = toFiniteCoord(d.customer_lat);
          const customerLng = toFiniteCoord(d.customer_lng);
          const showMiniMap =
            status === "OUT_FOR_DELIVERY" &&
            restaurantLat !== null &&
            restaurantLng !== null &&
            customerLat !== null &&
            customerLng !== null;

          return (
            <div
              key={`${messageId}-c-${cIdx}`}
              className="space-y-2 rounded-xl border p-2.5 text-xs"
              style={{
                backgroundColor: "var(--surface)",
                borderColor: "#1BA672",
              }}
            >
              <div className="flex items-center justify-between gap-2">
                <div className="min-w-0">
                  <div className="font-bold">
                    Order: {status.replaceAll("_", " ")}
                  </div>
                  <div
                    className="text-[10px]"
                    style={{ color: "var(--text-muted)" }}
                  >
                    {status === "DELIVERED"
                      ? "Delivered"
                      : status === "CANCELLED"
                        ? "Cancelled"
                        : `ETA ~${computeSyncedEtaMins(d, status)} mins`}
                  </div>
                </div>
                {oid && (
                  <Link
                    href={`/orders/${oid}`}
                    onClick={onNavigate}
                    className="shrink-0 rounded-lg px-2.5 py-1 text-[10px] font-bold text-white"
                    style={{ backgroundColor: "#1BA672" }}
                  >
                    Track →
                  </Link>
                )}
              </div>

              {showMiniMap && oid && (
                <Link
                  href={`/orders/${oid}`}
                  onClick={onNavigate}
                  aria-label="Open full live delivery tracking map"
                  className="block overflow-hidden rounded-xl border transition hover:opacity-95"
                  style={{ borderColor: "var(--border)" }}
                >
                  <LiveDeliveryMap
                    compact
                    restaurantName={String(d.restaurant_name ?? "Kitchen")}
                    restaurantLat={restaurantLat}
                    restaurantLng={restaurantLng}
                    customerLabel={String(d.delivery_address ?? "Your Delivery Pin")}
                    customerLat={customerLat}
                    customerLng={customerLng}
                    riderRatio={0.55}
                  />
                  <div
                    className="px-2 py-1 text-[10px] font-semibold"
                    style={{ backgroundColor: "var(--brand-soft)", color: "var(--brand)" }}
                  >
                    🛵 Out for delivery · Tap map to track live →
                  </div>
                </Link>
              )}
            </div>
          );
        }

        return null;
      })}
    </div>
  );
}
