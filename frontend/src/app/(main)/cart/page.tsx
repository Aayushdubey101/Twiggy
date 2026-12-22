"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import { apiRequest, formatINR } from "@/lib/api-client";
import { notifyCartUpdated } from "@/lib/events";
import { FALLBACK_FOOD_IMG, getFoodImage } from "@/lib/food-visuals";

interface CartItem {
  id: string;
  menu_item_id: string;
  dish_name: string;
  quantity: number;
  unit_price_paise: number;
  line_total_paise: number;
}

interface CartResponse {
  cart_id: string;
  restaurant_id: string | null;
  restaurant_name: string | null;
  version: number;
  items: CartItem[];
  subtotal_paise: number;
  item_count: number;
}

interface OrderPreview {
  confirmation_id: string;
  restaurant_name: string;
  subtotal_paise: number;
  delivery_fee_paise: number;
  tax_paise: number;
  total_paise: number;
  estimated_delivery_minutes: number;
  requires_high_value_approval: boolean;
}

const KITCHEN_OFFERS = [
  { code: "TWIGGY50", title: "Flat ₹50 OFF on orders above ₹299", badge: "BEST VALUE" },
  { code: "FREEDEL", title: "Free delivery partner fee on ₹199+", badge: "FREE DELIVERY" },
  { code: "JAINPURE", title: "100% dedicated Jain & Veg prep check", badge: "SAFETY" },
  { code: "FESTIVE20", title: "20% instant savings up to ₹80", badge: "LIMITED" },
];

function pickOffersForKitchen(seed: string) {
  let hash = 0;
  for (let i = 0; i < seed.length; i++) {
    hash = (hash * 33 + seed.charCodeAt(i)) >>> 0;
  }
  const first = KITCHEN_OFFERS[hash % KITCHEN_OFFERS.length];
  const second = KITCHEN_OFFERS[(hash + 1) % KITCHEN_OFFERS.length];
  return [first, second];
}

interface DishRecommendation {
  id: string;
  external_id: string;
  restaurant_id: string;
  name: string;
  category: string | null;
  price_paise: number;
  diet_type: string;
  is_jain_friendly: boolean;
  rating: number | null;
  image_url: string | null;
  reason: string;
}

export default function CartPage() {
  const router = useRouter();
  const [cart, setCart] = useState<CartResponse | null>(null);
  const [recommendations, setRecommendations] = useState<DishRecommendation[]>([]);
  const [addingRecId, setAddingRecId] = useState<string | null>(null);
  const [preview, setPreview] = useState<OrderPreview | null>(null);
  const [deliveryAddress, setDeliveryAddress] = useState("");
  const [cookingNote, setCookingNote] = useState("");
  const [selectedOffer, setSelectedOffer] = useState<string | null>(null);
  const [highValueApproved, setHighValueApproved] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadCart = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const data = await apiRequest<CartResponse>("/api/v1/cart");
      setCart(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sign in to view your cart.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadCart();
    const onCartUpdated = () => {
      void loadCart();
      setPreview(null);
    };
    window.addEventListener("twiggy:cart-updated", onCartUpdated);
    return () => window.removeEventListener("twiggy:cart-updated", onCartUpdated);
  }, [loadCart]);

  useEffect(() => {
    if (!cart?.restaurant_id || cart.items.length === 0) {
      setRecommendations([]);
      return;
    }
    const ids = cart.items.map((i) => i.menu_item_id).join(",");
    apiRequest<{ items: DishRecommendation[] }>(
      `/api/v1/restaurants/${cart.restaurant_id}/menu/recommendations?dish_ids=${encodeURIComponent(ids)}&limit=6`,
    )
      .then((res) => setRecommendations(res.items))
      .catch(() => setRecommendations([]));
  }, [cart?.restaurant_id, cart?.items]);

  async function addRecommendation(menuItemId: string) {
    setAddingRecId(menuItemId);
    setError("");
    try {
      const data = await apiRequest<CartResponse>("/api/v1/cart/items", {
        method: "POST",
        body: JSON.stringify({ menu_item_id: menuItemId, quantity: 1 }),
      });
      setCart(data);
      setPreview(null);
      notifyCartUpdated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not add item.");
    } finally {
      setAddingRecId(null);
    }
  }

  const kitchenOffers = useMemo(
    () => pickOffersForKitchen(cart?.restaurant_id || cart?.cart_id || "twiggy"),
    [cart?.restaurant_id, cart?.cart_id],
  );

  async function updateQty(menuItemId: string, nextQty: number) {
    setError("");
    try {
      const data =
        nextQty <= 0
          ? await apiRequest<CartResponse>(`/api/v1/cart/items/${menuItemId}`, {
              method: "DELETE",
            })
          : await apiRequest<CartResponse>(`/api/v1/cart/items/${menuItemId}`, {
              method: "PATCH",
              body: JSON.stringify({ quantity: nextQty }),
            });
      setCart(data);
      setPreview(null);
      notifyCartUpdated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update cart.");
    }
  }

  async function clearCart() {
    setError("");
    try {
      const data = await apiRequest<CartResponse>("/api/v1/cart", { method: "DELETE" });
      setCart(data);
      setPreview(null);
      notifyCartUpdated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to clear cart.");
    }
  }

  async function handlePreview() {
    setError("");
    try {
      const data = await apiRequest<OrderPreview>("/api/v1/orders/preview", {
        method: "POST",
      });
      setPreview(data);
      setHighValueApproved(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Order preview failed.");
    }
  }

  async function handlePlaceOrder() {
    if (!preview) return;
    setError("");
    try {
      const created = await apiRequest<{ id: string }>("/api/v1/orders", {
        method: "POST",
        body: JSON.stringify({
          confirmation_id: preview.confirmation_id,
          delivery_address: deliveryAddress.trim() || null,
          high_value_approved: highValueApproved,
        }),
      });
      notifyCartUpdated();
      router.push(created?.id ? `/orders/${created.id}` : "/orders");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Order placement failed.");
    }
  }

  if (loading) {
    return (
      <div className="mx-auto grid max-w-6xl gap-6 lg:grid-cols-12">
        <div className="skeleton h-64 rounded-2xl lg:col-span-7" />
        <div className="skeleton h-64 rounded-2xl lg:col-span-5" />
      </div>
    );
  }

  const estDelivery = preview ? preview.delivery_fee_paise : 3500;
  const estTax = preview ? preview.tax_paise : Math.round((cart?.subtotal_paise ?? 0) * 0.05);
  const estTotal = preview
    ? preview.total_paise
    : (cart?.subtotal_paise ?? 0) + estDelivery + estTax;

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-2xl font-extrabold tracking-tight">Checkout &amp; Cart</h1>
        <Link href="/" className="text-sm font-semibold underline" style={{ color: "var(--brand)" }}>
          + Add more dishes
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

      {!cart || cart.items.length === 0 ? (
        <div
          className="space-y-3 rounded-2xl border p-10 text-center"
          style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
        >
          <p className="text-base font-bold">Your cart is empty</p>
          <p className="text-sm" style={{ color: "var(--text-muted)" }}>
            Explore restaurants on the home page or ask Twiggy Genie in the bottom-right corner.
          </p>
          <Link
            href="/"
            className="inline-block rounded-xl px-5 py-2.5 text-sm font-semibold text-white"
            style={{ backgroundColor: "var(--brand)" }}
          >
            Browse Restaurants
          </Link>
        </div>
      ) : (
        <div className="grid items-stretch gap-6 lg:grid-cols-12">
          {/* Left Column: Items + Kitchen Offers + Cooking Note */}
          <div className="flex flex-col justify-between gap-4 lg:col-span-7">
            <section
              className="space-y-4 rounded-2xl border p-6 shadow-sm"
              style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
            >
              <div className="flex items-center justify-between border-b pb-3" style={{ borderColor: "var(--border)" }}>
                <div>
                  <h2 className="text-base font-bold">{cart.restaurant_name ?? "Selected Kitchen"}</h2>
                  <p className="text-xs" style={{ color: "var(--text-muted)" }}>
                    {cart.item_count} item(s) · Cart v{cart.version}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => void clearCart()}
                  className="text-xs font-semibold underline"
                  style={{ color: "var(--danger)" }}
                >
                  Clear Cart
                </button>
              </div>

              <ul className="divide-y" style={{ borderColor: "var(--border)" }}>
                {cart.items.map((item) => (
                  <li key={item.id} className="flex items-center justify-between gap-4 py-4">
                    <div className="flex items-center gap-3">
                      <div className="h-14 w-14 shrink-0 overflow-hidden rounded-xl bg-zinc-200">
                        {/* eslint-disable-next-line @next/next/no-img-element */}
                        <img
                          src={getFoodImage([item.dish_name, cart.restaurant_name], item.menu_item_id)}
                          alt={item.dish_name}
                          onError={(e) => {
                            e.currentTarget.src = FALLBACK_FOOD_IMG;
                          }}
                          className="h-full w-full object-cover"
                        />
                      </div>
                      <div>
                        <p className="text-sm font-bold sm:text-base">{item.dish_name}</p>
                        <p className="tabular text-xs" style={{ color: "var(--text-muted)" }}>
                          {formatINR(item.unit_price_paise)} each
                        </p>
                      </div>
                    </div>

                    <div className="flex items-center gap-3">
                      <div
                        className="inline-flex items-center gap-2.5 rounded-lg border px-2.5 py-1 text-sm font-bold"
                        style={{ borderColor: "var(--brand)", color: "#1BA672" }}
                      >
                        <button type="button" onClick={() => void updateQty(item.menu_item_id, item.quantity - 1)}>
                          −
                        </button>
                        <span className="tabular">{item.quantity}</span>
                        <button type="button" onClick={() => void updateQty(item.menu_item_id, item.quantity + 1)}>
                          +
                        </button>
                      </div>
                      <span className="tabular w-20 text-right text-sm font-bold">
                        {formatINR(item.line_total_paise)}
                      </span>
                    </div>
                  </li>
                ))}
              </ul>
            </section>

            {/* Smart Meal Completion Recommendations */}
            {recommendations.length > 0 && (
              <section
                className="space-y-3 rounded-2xl border p-5 shadow-sm"
                style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
              >
                <h3 className="text-sm font-bold">Complete your meal</h3>
                <div className="flex gap-3 overflow-x-auto pb-1">
                  {recommendations.map((rec) => {
                    const busy = addingRecId === rec.id;
                    return (
                      <div
                        key={rec.id}
                        className="flex w-40 shrink-0 flex-col justify-between gap-2 rounded-xl border p-2.5"
                        style={{
                          backgroundColor: "var(--surface-muted)",
                          borderColor: "var(--border)",
                        }}
                      >
                        <div className="space-y-1">
                          {/* eslint-disable-next-line @next/next/no-img-element */}
                          <img
                            src={rec.image_url || getFoodImage([rec.name, rec.category], rec.external_id)}
                            alt={rec.name}
                            onError={(e) => {
                              if (e.currentTarget.src !== FALLBACK_FOOD_IMG) {
                                e.currentTarget.src = FALLBACK_FOOD_IMG;
                              }
                            }}
                            className="h-20 w-full rounded-lg object-cover"
                          />
                          <span
                            className="inline-block rounded-full px-2 py-0.5 text-[10px] font-bold"
                            style={{ backgroundColor: "var(--brand-soft)", color: "var(--brand)" }}
                          >
                            {rec.reason}
                          </span>
                          <p className="line-clamp-1 text-xs font-bold">{rec.name}</p>
                        </div>
                        <div className="flex items-center justify-between gap-2">
                          <span className="tabular text-xs font-extrabold">
                            {formatINR(rec.price_paise)}
                          </span>
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => void addRecommendation(rec.id)}
                            className="rounded-lg border bg-white px-2.5 py-1 text-[10px] font-extrabold uppercase shadow-sm disabled:opacity-50"
                            style={{ borderColor: "var(--border)", color: "#1BA672" }}
                          >
                            {busy ? "..." : "ADD"}
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </section>
            )}

            {/* Kitchen Offers & Coupons Card */}
            <section
              className="space-y-3 rounded-2xl border p-5 shadow-sm"
              style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
            >
              <h3 className="text-sm font-bold">Available Kitchen Offers</h3>
              <div className="grid gap-2.5 sm:grid-cols-2">
                {kitchenOffers.map((offer) => {
                  const applied = selectedOffer === offer.code;
                  return (
                    <button
                      key={offer.code}
                      type="button"
                      onClick={() => setSelectedOffer(applied ? null : offer.code)}
                      className="rounded-xl border p-3 text-left transition hover:opacity-90"
                      style={{
                        backgroundColor: applied ? "var(--brand-soft)" : "var(--surface-muted)",
                        borderColor: applied ? "var(--brand)" : "var(--border)",
                      }}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-extrabold" style={{ color: "var(--brand)" }}>
                          {offer.code}
                        </span>
                        <span
                          className="rounded-full px-2 py-0.5 text-[10px] font-bold"
                          style={{ backgroundColor: "var(--amber-soft)", color: "#92400e" }}
                        >
                          {applied ? "SELECTED" : offer.badge}
                        </span>
                      </div>
                      <p className="mt-1 text-xs" style={{ color: "var(--text-muted)" }}>
                        {offer.title}
                      </p>
                    </button>
                  );
                })}
              </div>
            </section>

            {/* Cooking Instructions & Cancellation Policy */}
            <section
              className="space-y-2.5 rounded-2xl border p-5 shadow-sm"
              style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
            >
              <label htmlFor="cooking-note" className="block text-xs font-bold uppercase tracking-wide">
                Kitchen Instructions (Optional)
              </label>
              <input
                id="cooking-note"
                type="text"
                value={cookingNote}
                onChange={(e) => setCookingNote(e.target.value)}
                placeholder="e.g., Less spicy, no cutlery, pack gravy separately"
                className="w-full rounded-xl border px-3.5 py-2 text-sm"
                style={{ borderColor: "var(--border)", backgroundColor: "var(--bg)" }}
              />
              <p className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                Free cancellation available while order is PLACED, ACCEPTED, or PREPARING.
              </p>
            </section>
          </div>

          {/* Right Column: Fixed-height Bill & In-place Confirmation (zero jump) */}
          <aside className="flex flex-col lg:col-span-5">
            <div
              className="flex flex-1 flex-col justify-between gap-4 rounded-2xl border p-6 shadow-sm"
              style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
            >
              <div className="space-y-4">
                <h2 className="text-base font-bold">Delivery &amp; Bill Summary</h2>

                <div>
                  <label htmlFor="checkout-address" className="mb-1 block text-xs font-semibold uppercase tracking-wide">
                    Delivery Note / Address (Optional)
                  </label>
                  <input
                    id="checkout-address"
                    type="text"
                    placeholder="Uses your profile city/address if left blank"
                    value={deliveryAddress}
                    onChange={(e) => setDeliveryAddress(e.target.value)}
                    className="w-full rounded-xl border px-3.5 py-2 text-sm"
                    style={{ borderColor: "var(--border)", backgroundColor: "var(--bg)" }}
                  />
                </div>

                <div className="tabular space-y-1.5 border-t pt-3 text-sm" style={{ borderColor: "var(--border)" }}>
                  <div className="flex justify-between">
                    <span style={{ color: "var(--text-muted)" }}>Item Total</span>
                    <span className="font-semibold">{formatINR(cart.subtotal_paise)}</span>
                  </div>
                  <div className="flex justify-between">
                    <span style={{ color: "var(--text-muted)" }}>Delivery Fee</span>
                    <span>{formatINR(estDelivery)}</span>
                  </div>
                  <div className="flex justify-between">
                    <span style={{ color: "var(--text-muted)" }}>GST &amp; Kitchen Charges (5%)</span>
                    <span>{formatINR(estTax)}</span>
                  </div>
                  {selectedOffer && (
                    <div className="flex justify-between text-xs font-semibold" style={{ color: "#15803d" }}>
                      <span>Promo Tag ({selectedOffer})</span>
                      <span>Applied at checkout</span>
                    </div>
                  )}
                  <div className="flex justify-between border-t pt-2.5 text-base font-extrabold" style={{ borderColor: "var(--border)" }}>
                    <span>{preview ? `To Pay (ETA ${preview.estimated_delivery_minutes}m)` : "Estimated Total"}</span>
                    <span>{formatINR(estTotal)}</span>
                  </div>
                </div>
              </div>

              {/* In-place confirmation slot: preserves exact card height before & after preview */}
              <div className="space-y-3 border-t pt-3" style={{ borderColor: "var(--border)" }}>
                <div
                  className="rounded-xl p-3 text-xs"
                  style={{
                    backgroundColor: preview ? "var(--brand-soft)" : "var(--surface-muted)",
                    color: preview ? "var(--brand)" : "var(--text-muted)",
                  }}
                >
                  {preview ? (
                    <>
                      <div className="font-bold">Single-Use Confirmation ID Issued</div>
                      <div className="mt-0.5 break-all font-mono">{preview.confirmation_id}</div>
                    </>
                  ) : (
                    <>
                      <div className="font-bold" style={{ color: "var(--text)" }}>
                        Step 2: Explicit Order Confirmation
                      </div>
                      <div className="mt-0.5">
                        Click below to lock live prices &amp; generate your single-use confirmation ID.
                      </div>
                    </>
                  )}
                </div>

                {preview?.requires_high_value_approval && (
                  <label
                    className="flex items-center gap-2 rounded-xl p-3 text-xs font-semibold"
                    style={{ backgroundColor: "var(--amber-soft)", color: "#78350f" }}
                  >
                    <input
                      type="checkbox"
                      checked={highValueApproved}
                      onChange={(e) => setHighValueApproved(e.target.checked)}
                    />
                    I explicitly approve this order exceeding ₹2,000.
                  </label>
                )}

                {!preview ? (
                  <button
                    type="button"
                    onClick={() => void handlePreview()}
                    className="w-full rounded-xl px-4 py-3 text-sm font-bold text-white transition hover:opacity-95"
                    style={{ backgroundColor: "var(--brand)" }}
                  >
                    Preview Order &amp; Generate Confirmation ID
                  </button>
                ) : (
                  <button
                    type="button"
                    disabled={preview.requires_high_value_approval && !highValueApproved}
                    onClick={() => void handlePlaceOrder()}
                    className="w-full rounded-xl px-4 py-3 text-sm font-extrabold text-white disabled:opacity-50"
                    style={{ backgroundColor: "#1BA672" }}
                  >
                    Confirm &amp; Place Order
                  </button>
                )}
              </div>
            </div>
          </aside>
        </div>
      )}
    </div>
  );
}
