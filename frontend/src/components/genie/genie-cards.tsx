"use client";

import { useState } from "react";
import Link from "next/link";
import { LiveDeliveryMap } from "@/components/order/live-delivery-map";
import { formatINR } from "@/lib/api-client";
import { computeSyncedEtaMins } from "@/lib/eta";
import type { GenieCard } from "@/types/restaurant.types";

export interface DeliveryOverride {
  delivery_address?: string;
  delivery_city?: string;
}

interface GenieCardsListProps {
  messageId: string;
  cards: GenieCard[];
  cartQtyMap?: Record<string, number>;
  onQuickAdd: (menuItemId: string, dishName: string) => void;
  onUpdateQty?: (menuItemId: string, nextQty: number) => void;
  onConfirmOrder: (
    confirmationId: string,
    deliveryOverride?: DeliveryOverride,
    paymentMethod?: "cod" | "online",
  ) => void | Promise<unknown>;
  onRefreshPreview?: (oldConfirmationId: string) => void | Promise<unknown>;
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

export function GenieCardsList({
  messageId,
  cards,
  cartQtyMap,
  onQuickAdd,
  onUpdateQty,
  onConfirmOrder,
  onRefreshPreview,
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
          const imageUrl = typeof d.image_url === "string" && d.image_url.trim() ? d.image_url : null;
          const restStatus = typeof d.status === "string" ? d.status.toLowerCase() : "active";
          const isUnavailable = d.is_open === false || restStatus === "deleted" || restStatus === "inactive";
          return (
            <div
              key={`${messageId}-c-${cIdx}`}
              className={`flex items-center justify-between gap-2 rounded-xl border p-2.5 text-xs ${
                isUnavailable ? "opacity-65" : ""
              }`}
              style={{
                backgroundColor: "var(--surface)",
                borderColor: "var(--border)",
              }}
            >
              <div className="flex min-w-0 items-center gap-2">
                {imageUrl && (
                  <img
                    src={imageUrl}
                    alt={String(d.name ?? "Restaurant")}
                    className="h-9 w-9 shrink-0 rounded-lg object-cover"
                    loading="lazy"
                  />
                )}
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
                    {isUnavailable && (
                      <span
                        className="shrink-0 rounded px-1 py-0.5 text-[9px] font-bold"
                        style={{
                          backgroundColor: "var(--danger-soft)",
                          color: "var(--danger)",
                        }}
                      >
                        Unavailable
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
              </div>
              {rid && !isUnavailable && (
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
          const dishImg = typeof d.image_url === "string" && d.image_url.trim() ? d.image_url : null;
          const isDishUnavailable = d.is_available === false;
          return (
            <div
              key={`${messageId}-c-${cIdx}`}
              className={`flex items-center justify-between gap-2 rounded-xl border p-2.5 text-xs ${
                isDishUnavailable ? "opacity-65" : ""
              }`}
              style={{
                backgroundColor: "var(--surface)",
                borderColor: "var(--border)",
              }}
            >
              <div className="flex min-w-0 items-center gap-2">
                {dishImg && (
                  <img
                    src={dishImg}
                    alt={dishName}
                    className="h-9 w-9 shrink-0 rounded-lg object-cover"
                    loading="lazy"
                  />
                )}
                <div className="min-w-0">
                  <div className="flex items-center gap-1.5">
                    <span className="truncate font-bold">{dishName}</span>
                    {isDishUnavailable && (
                      <span
                        className="shrink-0 rounded px-1 py-0.5 text-[9px] font-bold"
                        style={{
                          backgroundColor: "var(--danger-soft)",
                          color: "var(--danger)",
                        }}
                      >
                        Unavailable
                      </span>
                    )}
                  </div>
                  <div
                    className="truncate text-[10px]"
                    style={{ color: "var(--text-muted)" }}
                  >
                    {String(d.restaurant_name ?? "")} ·{" "}
                    {formatINR(Number(d.price_paise ?? 0))}
                  </div>
                </div>
              </div>
              {mid && (() => {
                const qty = cartQtyMap?.[mid] ?? 0;
                if (qty > 0 && onUpdateQty) {
                  return (
                    <div
                      className="flex shrink-0 items-center gap-1.5 rounded-lg border bg-white px-1.5 py-0.5 text-[11px] font-extrabold"
                      style={{ borderColor: "#1BA672", color: "#1BA672" }}
                    >
                      <button
                        type="button"
                        aria-label={`Decrease quantity of ${dishName}`}
                        onClick={() => onUpdateQty(mid, qty - 1)}
                        className="px-1"
                      >
                        −
                      </button>
                      <span className="tabular min-w-[14px] text-center">{qty}</span>
                      <button
                        type="button"
                        aria-label={`Increase quantity of ${dishName}`}
                        onClick={() => onUpdateQty(mid, qty + 1)}
                        className="px-1"
                      >
                        +
                      </button>
                    </div>
                  );
                }
                return (
                  <button
                    type="button"
                    disabled={isDishUnavailable}
                    onClick={() => onQuickAdd(mid, dishName)}
                    className="shrink-0 rounded-lg border bg-white px-2.5 py-1 text-[10px] font-extrabold uppercase disabled:cursor-not-allowed disabled:opacity-50"
                    style={{ borderColor: "var(--border)", color: "#1BA672" }}
                  >
                    {isDishUnavailable ? "N/A" : "ADD"}
                  </button>
                );
              })()}
            </div>
          );
        }

        if (card.card_type === "order_preview") {
          const confId = String(d.confirmation_id ?? "");
          const defaultAddr = typeof d.default_delivery_address === "string" ? d.default_delivery_address : "";
          const restCity = typeof d.restaurant_city === "string" ? d.restaurant_city : "";
          const alreadyPlaced = d.placed === true;
          const isStale = d.stale === true;
          const initialPaymentMode = d.default_payment_mode === "online" ? "online" : "cod";
          return (
            <OrderPreviewCard
              key={`${messageId}-c-${cIdx}`}
              restaurantName={String(d.restaurant_name ?? "")}
              restaurantCity={restCity}
              defaultAddress={defaultAddr}
              totalPaise={Number(d.total_paise ?? 0)}
              confirmationId={confId}
              alreadyPlaced={alreadyPlaced}
              isStale={isStale}
              initialPaymentMode={initialPaymentMode}
              onConfirmOrder={onConfirmOrder}
              onRefreshPreview={onRefreshPreview}
            />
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
                  {status !== "CANCELLED" && status !== "DELIVERED" && (
                    d.payment_mode === "online" ? (
                      <div className="mt-0.5 text-[10px] font-semibold" style={{ color: "#15803d" }}>
                        ✓ Your payment is successful. Delivery partner will deliver your order soon.
                      </div>
                    ) : Number(d.total_paise ?? 0) > 0 ? (
                      <div className="mt-0.5 text-[10px] font-semibold" style={{ color: "var(--text)" }}>
                        Pay {formatINR(Number(d.total_paise ?? 0))} to delivery agent when order arrives
                      </div>
                    ) : null
                  )}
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

interface OrderPreviewCardProps {
  restaurantName: string;
  restaurantCity: string;
  defaultAddress: string;
  totalPaise: number;
  confirmationId: string;
  alreadyPlaced?: boolean;
  isStale?: boolean;
  initialPaymentMode?: "cod" | "online";
  onConfirmOrder: (
    confirmationId: string,
    deliveryOverride?: DeliveryOverride,
    paymentMethod?: "cod" | "online",
  ) => void | Promise<unknown>;
  onRefreshPreview?: (oldConfirmationId: string) => void | Promise<unknown>;
}

function buildInlineQrMatrix(seed: string, size = 21): boolean[][] {
  let h = 2166136261;
  for (let i = 0; i < seed.length; i++) {
    h ^= seed.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  const grid: boolean[][] = Array.from({ length: size }, () => Array(size).fill(false));
  const paintFinder = (r0: number, c0: number) => {
    for (let r = 0; r < 7; r++) {
      for (let c = 0; c < 7; c++) {
        const border = r === 0 || r === 6 || c === 0 || c === 6;
        const inner = r >= 2 && r <= 4 && c >= 2 && c <= 4;
        grid[r0 + r][c0 + c] = border || inner;
      }
    }
  };
  paintFinder(0, 0);
  paintFinder(0, size - 7);
  paintFinder(size - 7, 0);
  for (let r = 0; r < size; r++) {
    for (let c = 0; c < size; c++) {
      const inFinder =
        (r < 8 && c < 8) || (r < 8 && c >= size - 8) || (r >= size - 8 && c < 8);
      if (inFinder) continue;
      h ^= (r * 31 + c * 17) & 0xff;
      h = Math.imul(h, 16777619);
      grid[r][c] = (h >>> 0) % 3 !== 0;
    }
  }
  return grid;
}

function OrderPreviewCard({
  restaurantName,
  restaurantCity,
  defaultAddress,
  totalPaise,
  confirmationId,
  alreadyPlaced = false,
  isStale = false,
  initialPaymentMode = "cod",
  onConfirmOrder,
  onRefreshPreview,
}: OrderPreviewCardProps) {
  const [editing, setEditing] = useState(false);
  const [addr, setAddr] = useState(defaultAddress);
  const [city, setCity] = useState(restaurantCity);
  const [paymentMode, setPaymentMode] = useState<"cod" | "online">(initialPaymentMode);
  const [submitting, setSubmitting] = useState(false);
  const [refreshing, setRefreshing] = useState(false);

  const qrMatrix = buildInlineQrMatrix(`twiggy:${confirmationId}:${totalPaise}`);

  const payUrl = `/payment?${new URLSearchParams({
    confirmation_id: confirmationId,
    amount: String(totalPaise),
    restaurant: restaurantName,
    city: city.trim() || restaurantCity || "",
    address: addr.trim() || defaultAddress || "",
  }).toString()}`;

  return (
    <div
      className="space-y-2 rounded-xl border p-2.5 text-xs"
      style={{
        backgroundColor: "var(--surface)",
        borderColor: "var(--brand)",
      }}
    >
      <div className="font-bold">
        Order Preview · {restaurantName}
        {restaurantCity ? ` (${restaurantCity})` : ""}
      </div>
      <div className="tabular text-[11px]">
        Total: <strong>{formatINR(totalPaise)}</strong> (incl. delivery &amp; GST)
      </div>
      <div className="flex items-center justify-between gap-2 text-[10px]" style={{ color: "var(--text-muted)" }}>
        <span className="truncate">
          Deliver to: {addr || defaultAddress || "Profile address"}
          {city ? `, ${city}` : ""}
        </span>
        <button
          type="button"
          onClick={() => setEditing((v) => !v)}
          className="shrink-0 font-bold underline"
          style={{ color: "var(--brand)" }}
        >
          {editing ? "Done" : "Change"}
        </button>
      </div>
      {editing && (
        <div className="space-y-1.5 rounded-lg border p-2" style={{ borderColor: "var(--border)", backgroundColor: "var(--bg)" }}>
          <input
            type="text"
            value={addr}
            onChange={(e) => setAddr(e.target.value)}
            placeholder="Delivery address (e.g. Swaroop Nagar, Kanpur)"
            className="w-full rounded-md border px-2 py-1 text-[11px]"
            style={{ borderColor: "var(--border)", backgroundColor: "var(--surface)" }}
          />
          <input
            type="text"
            value={city}
            onChange={(e) => setCity(e.target.value)}
            placeholder="Delivery city (e.g. Kanpur)"
            className="w-full rounded-md border px-2 py-1 text-[11px]"
            style={{ borderColor: "var(--border)", backgroundColor: "var(--surface)" }}
          />
        </div>
      )}
      <div className="flex gap-1.5 text-[10px]">
        <button
          type="button"
          onClick={() => setPaymentMode("cod")}
          className="flex-1 rounded-lg border py-1 font-bold transition"
          style={{
            backgroundColor: paymentMode === "cod" ? "var(--brand-soft)" : "var(--bg)",
            borderColor: paymentMode === "cod" ? "var(--brand)" : "var(--border)",
            color: paymentMode === "cod" ? "var(--brand)" : "var(--text-muted)",
          }}
        >
          Cash on Delivery
        </button>
        <button
          type="button"
          onClick={() => setPaymentMode("online")}
          className="flex-1 rounded-lg border py-1 font-bold transition"
          style={{
            backgroundColor: paymentMode === "online" ? "var(--brand-soft)" : "var(--bg)",
            borderColor: paymentMode === "online" ? "var(--brand)" : "var(--border)",
            color: paymentMode === "online" ? "var(--brand)" : "var(--text-muted)",
          }}
        >
          Online (UPI / QR)
        </button>
      </div>
      {alreadyPlaced ? (
        <div
          className="rounded-lg px-2.5 py-2 text-center text-[11px] font-bold"
          style={{ backgroundColor: "#dcfce7", color: "#15803d" }}
        >
          ✓ Order Placed (preview closed)
        </div>
      ) : isStale ? (
        <div
          className="space-y-2 rounded-lg border p-2.5 text-center"
          style={{ borderColor: "var(--brand)", backgroundColor: "var(--amber-soft)" }}
        >
          <div className="text-[11px] font-semibold" style={{ color: "#92400e" }}>
            Your cart changed after this preview was created.
          </div>
          <button
            type="button"
            disabled={refreshing}
            onClick={async () => {
              if (!onRefreshPreview) return;
              setRefreshing(true);
              try {
                await onRefreshPreview(confirmationId);
              } finally {
                setRefreshing(false);
              }
            }}
            className="w-full rounded-lg py-1.5 text-[11px] font-bold text-white disabled:opacity-50"
            style={{ backgroundColor: "var(--brand)" }}
          >
            {refreshing ? "Updating total & QR..." : "Refresh Total & QR"}
          </button>
        </div>
      ) : (
        confirmationId &&
        (paymentMode === "cod" ? (
          <button
            type="button"
            disabled={submitting}
            onClick={async () => {
              setSubmitting(true);
              try {
                await onConfirmOrder(
                  confirmationId,
                  {
                    delivery_address: addr.trim() || undefined,
                    delivery_city: city.trim() || restaurantCity || undefined,
                  },
                  "cod",
                );
              } finally {
                setSubmitting(false);
              }
            }}
            className="w-full rounded-lg py-1.5 text-[11px] font-bold text-white disabled:opacity-50"
            style={{ backgroundColor: "#1BA672" }}
          >
            {submitting ? "Placing order..." : "Confirm & Place Order (COD)"}
          </button>
        ) : (
          <div className="space-y-2 rounded-lg border p-2.5 text-center" style={{ borderColor: "var(--border)", backgroundColor: "var(--bg)" }}>
            <div className="text-[10px] font-bold uppercase tracking-wide" style={{ color: "var(--text-muted)" }}>
              Scan &amp; Pay (UPI / QR)
            </div>
            <div className="mx-auto inline-block rounded-lg border bg-white p-1.5">
              <svg width={116} height={116} viewBox="0 0 21 21" role="img" aria-label="Inline UPI QR Code">
                <rect width="21" height="21" fill="#ffffff" />
                {qrMatrix.map((row, r) =>
                  row.map((cell, c) =>
                    cell ? <rect key={`${r}-${c}`} x={c} y={r} width="1" height="1" fill="#111827" /> : null,
                  ),
                )}
              </svg>
            </div>
            <button
              type="button"
              disabled={submitting}
              onClick={async () => {
                setSubmitting(true);
                try {
                  await onConfirmOrder(
                    confirmationId,
                    {
                      delivery_address: addr.trim() || undefined,
                      delivery_city: city.trim() || restaurantCity || undefined,
                    },
                    "online",
                  );
                } finally {
                  setSubmitting(false);
                }
              }}
              className="w-full rounded-lg py-1.5 text-[11px] font-extrabold text-white disabled:opacity-50"
              style={{ backgroundColor: "#1BA672" }}
            >
              {submitting ? "Confirming payment..." : `Pay Now ${formatINR(totalPaise)} & Place Order`}
            </button>
            <Link
              href={payUrl}
              className="block text-[10px] underline"
              style={{ color: "var(--text-muted)" }}
            >
              Open full payment page →
            </Link>
          </div>
        ))
      )}
      <div className="text-right text-[10px]" style={{ color: "var(--text-muted)" }}>
        <Link href="/legal/refund" className="underline hover:opacity-80">
          Refund Policy
        </Link>
      </div>
    </div>
  );
}
