"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { ApiError, apiRequest, formatINR, getStoredToken } from "@/lib/api-client";
import { SUPPORTED_CITIES, notifyCartUpdated } from "@/lib/events";
import { FALLBACK_FOOD_IMG, getFoodImage } from "@/lib/food-visuals";

interface CartItem {
  id: string;
  menu_item_id: string;
  restaurant_id?: string | null;
  restaurant_name?: string | null;
  dish_name: string;
  quantity: number;
  unit_price_paise: number;
  line_total_paise: number;
}

interface CartRestaurantGroup {
  restaurant_id: string;
  restaurant_name: string;
  restaurant_city?: string | null;
  subtotal_paise: number;
  items: CartItem[];
}

interface CartResponse {
  cart_id: string;
  restaurant_id: string | null;
  restaurant_name: string | null;
  version: number;
  items: CartItem[];
  groups?: CartRestaurantGroup[];
  subtotal_paise: number;
  item_count: number;
}

interface OrderPreview {
  confirmation_id: string;
  restaurant_name: string;
  restaurant_city?: string;
  default_delivery_address?: string | null;
  subtotal_paise: number;
  delivery_fee_paise: number;
  tax_paise: number;
  total_paise: number;
  estimated_delivery_minutes: number;
  requires_high_value_approval: boolean;
}

interface ProfileLite {
  city: string;
  address: string | null;
  diet: string;
  allergens: string[];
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
  const [deliveryCity, setDeliveryCity] = useState("");
  const [profileDiet, setProfileDiet] = useState<string | null>(null);
  const [profileAllergens, setProfileAllergens] = useState<string[]>([]);
  const [profileLoaded, setProfileLoaded] = useState(false);
  const [cookingNote, setCookingNote] = useState("");
  const [paymentMode, setPaymentMode] = useState<"cod" | "online">("cod");
  const [highValueApproved, setHighValueApproved] = useState(false);
  const [requiresAuth, setRequiresAuth] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadCart = useCallback(async () => {
    setLoading(true);
    setError("");
    if (!getStoredToken()) {
      setRequiresAuth(true);
      setCart(null);
      setLoading(false);
      return;
    }
    setRequiresAuth(false);
    try {
      const data = await apiRequest<CartResponse>("/api/v1/cart");
      setCart(data);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        setRequiresAuth(true);
        setCart(null);
      } else {
        setError(err instanceof Error ? err.message : "Could not load your cart.");
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!getStoredToken()) {
      setProfileLoaded(true);
      return;
    }
    void apiRequest<ProfileLite>("/api/v1/profile")
      .then((prof) => {
        if (prof.address) setDeliveryAddress((prev) => prev || prof.address || "");
        if (prof.city) setDeliveryCity((prev) => prev || prof.city);
        setProfileDiet(prof.diet || null);
        setProfileAllergens(Array.isArray(prof.allergens) ? prof.allergens : []);
      })
      .catch(() => {
        // Leave inputs editable if profile fetch fails.
      })
      .finally(() => setProfileLoaded(true));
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
    if (!cart?.restaurant_id || cart.items.length === 0 || !profileLoaded) {
      setRecommendations([]);
      return;
    }
    const ids = cart.items.map((i) => i.menu_item_id).join(",");
    const recParams = new URLSearchParams({ dish_ids: ids, limit: "6" });
    if (profileDiet) recParams.set("diet", profileDiet);
    if (profileAllergens.length > 0) {
      recParams.set("exclude_allergens", profileAllergens.join(","));
    }
    apiRequest<{ items: DishRecommendation[] }>(
      `/api/v1/restaurants/${cart.restaurant_id}/menu/recommendations?${recParams.toString()}`,
    )
      .then((res) => {
        const inCartNames = new Set(
          cart.items.map((i) => i.dish_name.trim().toLowerCase()),
        );
        const inCartIds = new Set(cart.items.map((i) => i.menu_item_id));
        setRecommendations(
          res.items.filter(
            (r) =>
              !inCartIds.has(r.id) &&
              !inCartNames.has(r.name.trim().toLowerCase()),
          ),
        );
      })
      .catch(() => setRecommendations([]));
  }, [cart?.restaurant_id, cart?.items, profileLoaded, profileDiet, profileAllergens]);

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
    if (!window.confirm("Remove all items from your cart?")) return;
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
    if (submitting) return;
    setSubmitting(true);
    setError("");
    try {
      const data = await apiRequest<OrderPreview>("/api/v1/orders/preview", {
        method: "POST",
      });
      setPreview(data);
      if (data.restaurant_city && !deliveryCity) {
        setDeliveryCity(data.restaurant_city);
      }
      if (data.default_delivery_address && !deliveryAddress) {
        setDeliveryAddress(data.default_delivery_address);
      }
      setHighValueApproved(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Order preview failed.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handlePlaceOrder() {
    if (!preview || submitting) return;
    setSubmitting(true);
    setError("");
    try {
      const baseAddress = deliveryAddress.trim();
      const note = cookingNote.trim();
      const finalAddress = note
        ? baseAddress
          ? `${baseAddress} (Note: ${note})`
          : `Note: ${note}`
        : baseAddress || null;
      const created = await apiRequest<{ id: string }>("/api/v1/orders", {
        method: "POST",
        body: JSON.stringify({
          confirmation_id: preview.confirmation_id,
          delivery_address: finalAddress,
          delivery_city: deliveryCity.trim() || preview.restaurant_city || null,
          high_value_approved: highValueApproved,
        }),
      });
      notifyCartUpdated();
      router.push(created?.id ? `/orders/${created.id}` : "/orders");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Order placement failed.");
    } finally {
      setSubmitting(false);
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

  if (requiresAuth) {
    return (
      <div
        className="mx-auto max-w-lg space-y-4 rounded-2xl border p-8 text-center"
        style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
      >
        <h1 className="text-xl font-bold">Checkout &amp; Cart</h1>
        <p className="text-sm" style={{ color: "var(--text-muted)" }}>
          Please sign in to view your cart and place orders.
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

  const kitchenCount = Math.max(
    1,
    cart?.groups && cart.groups.length > 0 ? cart.groups.length : 1,
  );
  const estDelivery = preview ? preview.delivery_fee_paise : 3500 * kitchenCount;
  const estTax = preview ? preview.tax_paise : Math.round((cart?.subtotal_paise ?? 0) * 0.05);
  const estTotal = preview
    ? preview.total_paise
    : (cart?.subtotal_paise ?? 0) + estDelivery + estTax;

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-2xl font-extrabold tracking-tight">Checkout &amp; Cart</h1>
        {cart && cart.items.length > 0 && cart.restaurant_id && (
          <div className="flex flex-wrap items-center gap-3">
            <button
              type="button"
              onClick={() => {
                void (async () => {
                  try {
                    const grp = await apiRequest<{ code: string }>("/api/v1/group-orders", {
                      method: "POST",
                      body: JSON.stringify({
                        restaurant_id: cart.restaurant_id,
                        title: `Group Order at ${cart.restaurant_name ?? "Twiggy"}`,
                      }),
                    });
                    router.push(`/group/${grp.code}`);
                  } catch (err) {
                    setError(err instanceof Error ? err.message : "Could not start group order.");
                  }
                })();
              }}
              className="rounded-lg border px-3 py-1 text-xs font-bold transition hover:opacity-85"
              style={{ borderColor: "var(--brand)", color: "var(--brand)" }}
            >
              Start Group Order
            </button>
            <Link
              href={`/restaurants/${cart.restaurant_id}`}
              className="text-sm font-semibold underline"
              style={{ color: "var(--brand)" }}
            >
              + Add more dishes
            </Link>
          </div>
        )}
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
        <div className="grid items-stretch gap-6 pb-24 lg:grid-cols-12">
          {/* Left Column: Items + Recommendations + Delivery Note */}
          <div className="flex min-w-0 flex-col justify-between gap-4 lg:col-span-7">
            <section
              className="space-y-4 overflow-hidden rounded-2xl border p-6 shadow-sm"
              style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
            >
              <div className="flex items-center justify-between border-b pb-3" style={{ borderColor: "var(--border)" }}>
                <div className="min-w-0">
                  <h2 className="truncate text-base font-bold">{cart.restaurant_name ?? "Selected Kitchen"}</h2>
                  <p className="text-xs" style={{ color: "var(--text-muted)" }}>
                    {cart.item_count} item(s) in your cart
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
                        {item.restaurant_name && kitchenCount > 1 && (
                          <p className="text-[11px] font-medium" style={{ color: "var(--brand)" }}>
                            {item.restaurant_name}
                          </p>
                        )}
                        <p className="tabular text-xs" style={{ color: "var(--text-muted)" }}>
                          {formatINR(item.unit_price_paise)} each
                        </p>
                      </div>
                    </div>

                    <div className="flex shrink-0 flex-wrap items-center justify-end gap-2 sm:gap-3">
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
                      <button
                        type="button"
                        onClick={() => void updateQty(item.menu_item_id, 0)}
                        className="text-[11px] font-semibold underline"
                        style={{ color: "var(--danger)" }}
                        aria-label={`Remove ${item.dish_name}`}
                      >
                        Remove
                      </button>
                    </div>
                  </li>
                ))}
              </ul>
            </section>

            {/* Smart Meal Completion Recommendations */}
            {recommendations.length > 0 && (
              <section
                className="max-w-full space-y-3 overflow-hidden rounded-2xl border p-5 shadow-sm"
                style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
              >
                <h3 className="text-sm font-bold">Complete your meal</h3>
                <div className="flex gap-3 overflow-x-auto pb-1 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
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

            {/* Cooking Instructions & Cancellation Policy */}
            <section
              className="space-y-2.5 rounded-2xl border p-5 shadow-sm"
              style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
            >
              <label htmlFor="cooking-note" className="block text-xs font-bold uppercase tracking-wide">
                Kitchen / Packaging Note (Optional)
              </label>
              <input
                id="cooking-note"
                type="text"
                maxLength={140}
                value={cookingNote}
                onChange={(e) => setCookingNote(e.target.value)}
                placeholder="e.g., Less spicy, no cutlery, pack gravy separately"
                className="w-full rounded-xl border px-3.5 py-2 text-sm"
                style={{ borderColor: "var(--border)", backgroundColor: "var(--bg)" }}
              />
              <p className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                Free cancellation is available before dispatch (while placed, accepted, or preparing). Notes cannot override dietary or allergen checks.
              </p>
            </section>
          </div>

          {/* Right Column: Fixed-height Bill & In-place Confirmation (zero jump) */}
          <aside className="flex min-w-0 flex-col lg:col-span-5">
            <div
              className="flex flex-1 flex-col justify-between gap-4 overflow-hidden rounded-2xl border p-6 shadow-sm"
              style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
            >
              <div className="space-y-4">
                <h2 className="text-base font-bold">Delivery &amp; Bill Summary</h2>

                <div>
                  <label htmlFor="checkout-city" className="mb-1 block text-xs font-semibold uppercase tracking-wide">
                    Delivery City
                  </label>
                  <select
                    id="checkout-city"
                    value={deliveryCity}
                    onChange={(e) => {
                      setDeliveryCity(e.target.value);
                      setPreview(null);
                    }}
                    className="w-full rounded-xl border px-3.5 py-2 text-sm"
                    style={{ borderColor: "var(--border)", backgroundColor: "var(--bg)" }}
                  >
                    <option value="">Use profile city</option>
                    {SUPPORTED_CITIES.map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label htmlFor="checkout-address" className="mb-1 block text-xs font-semibold uppercase tracking-wide">
                    Delivery Address (Optional)
                  </label>
                  <input
                    id="checkout-address"
                    type="text"
                    placeholder="Uses your profile address if left blank"
                    value={deliveryAddress}
                    onChange={(e) => {
                      setDeliveryAddress(e.target.value);
                      setPreview(null);
                    }}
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
                    <span style={{ color: "var(--text-muted)" }}>
                      {kitchenCount > 1 ? `Delivery Fee (${kitchenCount} kitchens)` : "Delivery Fee"}
                    </span>
                    <span>{formatINR(estDelivery)}</span>
                  </div>
                  <div className="flex justify-between">
                    <span style={{ color: "var(--text-muted)" }}>GST &amp; Kitchen Charges (5%)</span>
                    <span>{formatINR(estTax)}</span>
                  </div>
                  <p className="pt-1 text-[11px]" style={{ color: "var(--text-muted)" }}>
                    Final total is calculated and locked by the server during order preview. Promo coupons are not currently active.
                  </p>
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
                      <div className="font-bold">Prices Locked &amp; Ready to Confirm</div>
                      <div className="mt-0.5 break-all font-mono">{preview.confirmation_id}</div>
                    </>
                  ) : (
                    <>
                      <div className="font-bold" style={{ color: "var(--text)" }}>
                        Price Lock &amp; Confirmation
                      </div>
                      <div className="mt-0.5">
                        Click below to verify live prices and prepare your order confirmation.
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

                {preview && (
                  <div className="flex gap-2 text-xs">
                    <button
                      type="button"
                      onClick={() => setPaymentMode("cod")}
                      className="flex-1 rounded-xl border py-2 font-bold transition"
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
                      className="flex-1 rounded-xl border py-2 font-bold transition"
                      style={{
                        backgroundColor: paymentMode === "online" ? "var(--brand-soft)" : "var(--bg)",
                        borderColor: paymentMode === "online" ? "var(--brand)" : "var(--border)",
                        color: paymentMode === "online" ? "var(--brand)" : "var(--text-muted)",
                      }}
                    >
                      Online (UPI / QR)
                    </button>
                  </div>
                )}

                {error && (
                  <div
                    className="rounded-xl px-3 py-2 text-xs font-medium"
                    style={{ backgroundColor: "var(--danger-soft)", color: "var(--danger)" }}
                  >
                    {error}
                  </div>
                )}

                {!preview ? (
                  <button
                    type="button"
                    disabled={submitting}
                    onClick={() => void handlePreview()}
                    className="w-full rounded-xl px-4 py-3 text-sm font-bold text-white transition hover:opacity-95 disabled:opacity-50"
                    style={{ backgroundColor: "var(--brand)" }}
                  >
                    {submitting ? "Verifying prices..." : "Preview Order & Lock Total"}
                  </button>
                ) : paymentMode === "online" ? (
                  <Link
                    href={`/payment?${new URLSearchParams({
                      confirmation_id: preview.confirmation_id,
                      amount: String(preview.total_paise),
                      restaurant: preview.restaurant_name,
                      city: deliveryCity.trim() || preview.restaurant_city || "",
                      address: deliveryAddress.trim() || preview.default_delivery_address || "",
                      high_value: highValueApproved ? "1" : "0",
                    }).toString()}`}
                    className="block w-full rounded-xl px-4 py-3 text-center text-sm font-extrabold text-white transition hover:opacity-95"
                    style={{ backgroundColor: "var(--brand)" }}
                  >
                    Pay Online (UPI / QR) →
                  </Link>
                ) : (
                  <button
                    type="button"
                    disabled={submitting || (preview.requires_high_value_approval && !highValueApproved)}
                    onClick={() => void handlePlaceOrder()}
                    className="w-full rounded-xl px-4 py-3 text-sm font-extrabold text-white disabled:opacity-50"
                    style={{ backgroundColor: "#1BA672" }}
                  >
                    {submitting ? "Placing order..." : "Confirm & Place Order (COD)"}
                  </button>
                )}
                <div className="text-right text-[11px]" style={{ color: "var(--text-muted)" }}>
                  <Link href="/legal/refund" className="underline hover:opacity-80">
                    Refund &amp; Cancellation Policy
                  </Link>
                </div>
              </div>
            </div>
          </aside>
        </div>
      )}
    </div>
  );
}
