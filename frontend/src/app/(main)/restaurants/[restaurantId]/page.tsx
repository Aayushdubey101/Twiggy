"use client";

import Link from "next/link";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import { apiRequest, formatINR, getStoredToken } from "@/lib/api-client";
import { notifyCartUpdated } from "@/lib/events";
import { FALLBACK_FOOD_IMG, getFoodImage } from "@/lib/food-visuals";
import type { CartState, MenuItem, RestaurantMenu, RestaurantSummary } from "@/types/restaurant.types";

function dietSymbol(dietType: string, isJain: boolean) {
  const isVeg = dietType === "veg" || dietType === "jain";
  const color = isVeg ? "#15803d" : dietType === "eggetarian" ? "#b45309" : "#dc2626";
  return (
    <span className="inline-flex items-center gap-1.5">
      <span
        className="inline-flex h-4 w-4 items-center justify-center rounded-sm border-2"
        style={{ borderColor: color }}
      >
        <span className="h-2 w-2 rounded-full" style={{ backgroundColor: color }} />
      </span>
      {isJain && (
        <span
          className="rounded-full px-2 py-0.5 text-[10px] font-bold"
          style={{ backgroundColor: "var(--brand-soft)", color: "var(--brand)" }}
        >
          Jain
        </span>
      )}
    </span>
  );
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

export default function RestaurantMenuPage() {
  const params = useParams<{ restaurantId: string }>();
  const router = useRouter();
  const searchParams = useSearchParams();
  const restaurantId = params.restaurantId;
  const initialDish = searchParams.get("dish") ?? "";

  const [restaurant, setRestaurant] = useState<RestaurantSummary | null>(null);
  const [menu, setMenu] = useState<RestaurantMenu | null>(null);
  const [cart, setCart] = useState<CartState | null>(null);
  const [recommendations, setRecommendations] = useState<DishRecommendation[]>([]);
  const [dietFilter, setDietFilter] = useState<"" | "veg" | "jain" | "eggetarian" | "nonveg">("");
  const [searchDish, setSearchDish] = useState(initialDish);
  const [collapsedCategories, setCollapsedCategories] = useState<Record<string, boolean>>({});
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const menuQuery = dietFilter ? `?diet=${dietFilter}` : "";
      const [restData, menuData] = await Promise.all([
        apiRequest<RestaurantSummary>(`/api/v1/restaurants/${restaurantId}`),
        apiRequest<RestaurantMenu>(`/api/v1/restaurants/${restaurantId}/menu${menuQuery}`),
      ]);
      setRestaurant(restData);
      setMenu(menuData);

      if (getStoredToken()) {
        const cartData = await apiRequest<CartState>("/api/v1/cart");
        setCart(cartData);
      } else {
        setCart(null);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load menu");
    } finally {
      setLoading(false);
    }
  }, [restaurantId, dietFilter]);

  useEffect(() => {
    void loadData();
    const onCart = () => {
      if (getStoredToken()) {
        void apiRequest<CartState>("/api/v1/cart").then(setCart).catch(() => {});
      }
    };
    window.addEventListener("twiggy:cart-updated", onCart);
    return () => window.removeEventListener("twiggy:cart-updated", onCart);
  }, [loadData]);

  const cartQtyMap = useMemo(() => {
    const map = new Map<string, number>();
    for (const item of cart?.items ?? []) {
      map.set(item.menu_item_id, item.quantity);
    }
    return map;
  }, [cart]);

  const groupedDishes = useMemo(() => {
    if (!menu) {
      return [];
    }
    const q = searchDish.trim().toLowerCase();
    const dietMatched = menu.items.filter((item) => {
      if (!dietFilter) return true;
      const dt = (item.diet_type || "").toLowerCase();
      if (dietFilter === "veg") return dt === "veg" || dt === "jain";
      if (dietFilter === "jain") return dt === "jain";
      if (dietFilter === "eggetarian") return dt === "eggetarian" || dt === "egg";
      if (dietFilter === "nonveg") return dt === "nonveg";
      return true;
    });
    const filtered = q
      ? dietMatched.filter(
          (item) =>
            item.name.toLowerCase().includes(q) ||
            (item.category?.toLowerCase().includes(q) ?? false) ||
            (item.description?.toLowerCase().includes(q) ?? false),
        )
      : dietMatched;

    const groups = new Map<string, MenuItem[]>();
    for (const item of filtered) {
      const cat = item.category?.trim() || "Recommended";
      const list = groups.get(cat) ?? [];
      list.push(item);
      groups.set(cat, list);
    }
    return Array.from(groups.entries());
  }, [menu, searchDish, dietFilter]);

  useEffect(() => {
    if (!menu || !restaurant) {
      setRecommendations([]);
      return;
    }
    const cartIdsForRest =
      cart?.restaurant_id === restaurantId ? cart.items.map((i) => i.menu_item_id) : [];
    const visibleIds =
      searchDish.trim() && groupedDishes.length > 0
        ? groupedDishes.flatMap(([, list]) => list.map((d) => d.id)).slice(0, 6)
        : [];
    const seedIds = Array.from(new Set([...cartIdsForRest, ...visibleIds]));
    const params = new URLSearchParams({ limit: "6" });
    if (seedIds.length > 0) params.set("dish_ids", seedIds.join(","));
    if (dietFilter) params.set("diet", dietFilter);

    apiRequest<{ items: DishRecommendation[] }>(
      `/api/v1/restaurants/${restaurantId}/menu/recommendations?${params.toString()}`,
    )
      .then((res) => setRecommendations(res.items))
      .catch(() => setRecommendations([]));
  }, [menu, restaurant, restaurantId, cart, searchDish, groupedDishes, dietFilter]);

  async function handleAdd(menuItemId: string) {
    if (!getStoredToken()) {
      router.push("/login");
      return;
    }
    setBusyId(menuItemId);
    setError(null);
    try {
      const updated = await apiRequest<CartState>("/api/v1/cart/items", {
        method: "POST",
        body: JSON.stringify({ menu_item_id: menuItemId, quantity: 1 }),
      });
      setCart(updated);
      notifyCartUpdated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not add dish to cart");
    } finally {
      setBusyId(null);
    }
  }

  async function handleChangeQty(menuItemId: string, nextQty: number) {
    setBusyId(menuItemId);
    setError(null);
    try {
      const updated =
        nextQty <= 0
          ? await apiRequest<CartState>(`/api/v1/cart/items/${menuItemId}`, { method: "DELETE" })
          : await apiRequest<CartState>(`/api/v1/cart/items/${menuItemId}`, {
              method: "PATCH",
              body: JSON.stringify({ quantity: nextQty }),
            });
      setCart(updated);
      notifyCartUpdated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update quantity");
    } finally {
      setBusyId(null);
    }
  }

  if (loading) {
    return (
      <div className="mx-auto max-w-3xl space-y-5">
        <div className="skeleton h-52 w-full rounded-2xl" />
        <div className="skeleton h-12 w-full rounded-xl" />
        <div className="skeleton h-32 w-full rounded-2xl" />
      </div>
    );
  }

  if (!restaurant || !menu) {
    return (
      <div className="mx-auto max-w-3xl rounded-2xl border p-8 text-center" style={{ borderColor: "var(--border)" }}>
        <p className="font-semibold">Restaurant not found.</p>
        <Link href="/" className="mt-3 inline-block text-sm underline">
          Back to restaurants
        </Link>
      </div>
    );
  }

  const eta = restaurant.estimated_delivery_minutes ?? restaurant.avg_prep_time_minutes + 12;

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div className="text-xs" style={{ color: "var(--text-muted)" }}>
        <Link href="/" className="hover:underline">
          Home
        </Link>{" "}
        / {restaurant.city} / <span style={{ color: "var(--text)" }}>{restaurant.name}</span>
      </div>

      {/* Swiggy-style Restaurant Title & Cover Banner */}
      <section className="space-y-4">
        <h1 className="text-2xl font-extrabold tracking-tight sm:text-3xl">{restaurant.name}</h1>

        <div className="overflow-hidden rounded-2xl bg-zinc-200">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src={getFoodImage(restaurant.cuisines, restaurant.external_id)}
            alt={restaurant.name}
            className="h-48 w-full object-cover sm:h-60"
          />
        </div>

        <div
          className="space-y-2 rounded-2xl border p-4 shadow-sm"
          style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
        >
          <div className="flex flex-wrap items-center gap-2 text-sm font-bold">
            <span
              className="inline-flex h-5 w-5 items-center justify-center rounded-full text-[11px] text-white"
              style={{ backgroundColor: "#1BA672" }}
            >
              ★
            </span>
            <span className="tabular">{restaurant.rating.toFixed(1)}</span>
            <span>•</span>
            <span className="tabular">{formatINR(restaurant.price_for_two_paise)} for two</span>
          </div>

          <p className="text-xs font-semibold" style={{ color: "var(--brand)" }}>
            {restaurant.cuisines.join(", ")}
          </p>

          <p
            className="text-xs font-semibold"
            style={{ color: restaurant.is_open ? "#1BA672" : "var(--danger)" }}
          >
            {restaurant.is_open ? "Open now" : "Currently closed"}
            {restaurant.opens_at && restaurant.closes_at
              ? ` · ${restaurant.opens_at} - ${restaurant.closes_at}`
              : ""}
          </p>

          <div className="flex items-start gap-2.5 border-t pt-2.5 text-xs" style={{ borderColor: "var(--border)" }}>
            <div className="mt-1 flex flex-col items-center">
              <span className="h-2 w-2 rounded-full bg-zinc-400" />
              <span className="h-4 w-px bg-zinc-300" />
              <span className="h-2 w-2 rounded-full bg-zinc-400" />
            </div>
            <div className="space-y-1">
              <div>
                <span className="font-bold">Outlet</span>{" "}
                <span style={{ color: "var(--text-muted)" }}>
                  {restaurant.area ? `${restaurant.area}, ${restaurant.city}` : restaurant.city}
                </span>
              </div>
              <div className="tabular font-bold">{eta} mins</div>
            </div>
          </div>
        </div>
      </section>

      {error && (
        <div
          className="rounded-xl border p-3.5 text-sm"
          style={{
            backgroundColor: "var(--danger-soft)",
            borderColor: "var(--danger)",
            color: "var(--danger)",
          }}
        >
          {error}
        </div>
      )}

      {/* Swiggy-style Full-Width Gray Dish Search & Pill Toggles */}
      <div className="space-y-3">
        <input
          type="text"
          value={searchDish}
          onChange={(e) => setSearchDish(e.target.value)}
          placeholder="Search for dishes"
          className="w-full rounded-xl border px-4 py-3 text-center text-sm font-medium"
          style={{
            backgroundColor: "var(--surface-muted)",
            borderColor: "var(--border)",
          }}
        />

        {searchDish.trim() && (
          <div
            className="flex flex-wrap items-center justify-between gap-2 rounded-xl px-3.5 py-2 text-xs font-semibold"
            style={{ backgroundColor: "var(--brand-soft)", color: "var(--brand)" }}
          >
            <span>
              Filtered for &ldquo;{searchDish.trim()}&rdquo; (
              {groupedDishes.reduce((acc, [, list]) => acc + list.length, 0)} matching dish
              {groupedDishes.reduce((acc, [, list]) => acc + list.length, 0) === 1 ? "" : "es"})
            </span>
            <button
              type="button"
              onClick={() => setSearchDish("")}
              className="underline"
            >
              Show full menu ({menu?.total_items ?? 0})
            </button>
          </div>
        )}

        <div className="flex flex-wrap gap-2">
          {(
            [
              { key: "", label: "All" },
              { key: "veg", label: "● Veg" },
              { key: "jain", label: "Jain" },
              { key: "eggetarian", label: "Eggetarian" },
              { key: "nonveg", label: "Non-Veg" },
            ] as const
          ).map((opt) => {
            const active = dietFilter === opt.key;
            return (
              <button
                key={opt.key || "all"}
                type="button"
                onClick={() => setDietFilter(opt.key)}
                className="rounded-full border px-4 py-1.5 text-xs font-semibold transition"
                style={{
                  backgroundColor: active ? "var(--brand-soft)" : "var(--surface)",
                  borderColor: active ? "var(--brand)" : "var(--border)",
                  color: active ? "var(--brand)" : "var(--text)",
                }}
              >
                {opt.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* Collapsible Menu Category Accordions */}
      <div className="space-y-6">
        {groupedDishes.length === 0 && (
          <div
            className="rounded-2xl border p-8 text-center space-y-3"
            style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
          >
            <p className="text-base font-bold">
              No {dietFilter ? `${dietFilter} ` : ""}dishes found
              {searchDish.trim() ? ` for “${searchDish.trim()}”` : ""}
            </p>
            <p className="text-sm" style={{ color: "var(--text-muted)" }}>
              Try switching diet filter or clearing your search to view this restaurant&apos;s menu.
            </p>
            <button
              type="button"
              onClick={() => {
                setDietFilter("");
                setSearchDish("");
              }}
              className="rounded-full px-4 py-2 text-xs font-bold text-white"
              style={{ backgroundColor: "var(--brand)" }}
            >
              Show All Dishes
            </button>
          </div>
        )}
        {groupedDishes.map(([category, items]) => {
          const collapsed = Boolean(collapsedCategories[category]);
          return (
            <section
              key={category}
              className="border-t pt-4"
              style={{ borderColor: "var(--border)" }}
            >
              <button
                type="button"
                onClick={() =>
                  setCollapsedCategories((prev) => ({ ...prev, [category]: !prev[category] }))
                }
                className="flex w-full items-center justify-between py-1 text-left"
              >
                <h2 className="text-lg font-extrabold tracking-tight">
                  {category} ({items.length})
                </h2>
                <span className="text-sm font-bold">{collapsed ? "⌄" : "⌃"}</span>
              </button>

              {!collapsed && (
                <div className="mt-4 divide-y" style={{ borderColor: "var(--border)" }}>
                  {items.map((item) => {
                    const qty = cartQtyMap.get(item.id) ?? 0;
                    const busy = busyId === item.id;
                    return (
                      <article
                        key={item.id}
                        className="flex items-start justify-between gap-4 py-5"
                      >
                        <div className="flex-1 space-y-1.5">
                          {dietSymbol(item.diet_type, item.is_jain_friendly)}
                          <h3 className="text-base font-bold">{item.name}</h3>
                          <p className="tabular text-sm font-bold">
                            {formatINR(item.price_paise)}
                            {typeof item.rating === "number" && item.rating > 0 && (
                              <span
                                className="ml-2 text-xs font-semibold"
                                style={{ color: "#1BA672" }}
                              >
                                ★ {item.rating.toFixed(1)}
                              </span>
                            )}
                          </p>
                          {item.description && (
                            <p
                              className="line-clamp-2 max-w-lg text-xs leading-relaxed"
                              style={{ color: "var(--text-muted)" }}
                            >
                              {item.description}
                            </p>
                          )}
                          <div className="flex flex-wrap gap-1.5 pt-1 text-[11px]">
                            {(item.spice_level || item.spice_level_int != null) && (
                              <span
                                className="rounded-full px-2 py-0.5"
                                style={{ backgroundColor: "var(--surface-muted)" }}
                              >
                                {item.spice_level || "spice"}
                                {item.spice_level_int != null ? ` (${item.spice_level_int}/5)` : ""}
                              </span>
                            )}
                            {item.allergens === null ? (
                              <span
                                className="rounded-full px-2 py-0.5 font-medium"
                                style={{ backgroundColor: "var(--amber-soft)", color: "#92400e" }}
                              >
                                Allergens unverified
                              </span>
                            ) : item.allergens.length > 0 ? (
                              <span
                                className="rounded-full px-2 py-0.5 font-medium"
                                style={{
                                  backgroundColor: "var(--danger-soft)",
                                  color: "var(--danger)",
                                }}
                              >
                                Contains: {item.allergens.join(", ")}
                              </span>
                            ) : null}
                          </div>
                        </div>

                        {/* Swiggy-style Right Photo + Overlapping White ADD Button */}
                        <div className="relative mb-3 w-36 shrink-0">
                          <div className="h-32 w-36 overflow-hidden rounded-2xl bg-zinc-200">
                            {/* eslint-disable-next-line @next/next/no-img-element */}
                            <img
                              src={
                                item.image_url ||
                                getFoodImage(
                                  [item.name, item.category, ...restaurant.cuisines],
                                  item.external_id,
                                )
                              }
                              alt={item.name}
                              loading="lazy"
                              onError={(e) => {
                                if (e.currentTarget.src !== FALLBACK_FOOD_IMG) {
                                  e.currentTarget.src = FALLBACK_FOOD_IMG;
                                }
                              }}
                              className="h-full w-full object-cover"
                            />
                          </div>

                          <div className="absolute -bottom-3 left-1/2 -translate-x-1/2">
                            {!item.is_available || !restaurant.is_open ? (
                              <span
                                className="inline-block whitespace-nowrap rounded-lg border bg-white px-4 py-1.5 text-xs font-bold shadow"
                                style={{
                                  borderColor: "var(--border)",
                                  color: "var(--text-muted)",
                                }}
                              >
                                Unavailable
                              </span>
                            ) : qty > 0 ? (
                              <div
                                className="inline-flex items-center gap-3 rounded-lg border bg-white px-3 py-1.5 text-sm font-extrabold shadow-md"
                                style={{ borderColor: "var(--border)", color: "#1BA672" }}
                              >
                                <button
                                  type="button"
                                  disabled={busy}
                                  onClick={() => void handleChangeQty(item.id, qty - 1)}
                                >
                                  −
                                </button>
                                <span className="tabular">{qty}</span>
                                <button
                                  type="button"
                                  disabled={busy}
                                  onClick={() => void handleChangeQty(item.id, qty + 1)}
                                >
                                  +
                                </button>
                              </div>
                            ) : (
                              <button
                                type="button"
                                disabled={busy}
                                onClick={() => void handleAdd(item.id)}
                                className="rounded-lg border bg-white px-7 py-1.5 text-xs font-extrabold uppercase tracking-wide shadow-md transition hover:bg-zinc-50 disabled:opacity-50"
                                style={{ borderColor: "var(--border)", color: "#1BA672" }}
                              >
                                {busy ? "..." : "ADD"}
                              </button>
                            )}
                          </div>
                        </div>
                      </article>
                    );
                  })}
                </div>
              )}
            </section>
          );
        })}
      </div>

      {/* Smart Pairing Recommendations Strip */}
      {recommendations.length > 0 && (
        <section
          className="space-y-3 rounded-2xl border p-4 shadow-sm"
          style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
        >
          <div className="flex items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-extrabold tracking-tight">
                Pairs well with your order
              </h2>
              <p className="text-xs" style={{ color: "var(--text-muted)" }}>
                Complementary drinks, sweets &amp; sides from {restaurant.name}
              </p>
            </div>
          </div>
          <div className="flex gap-3 overflow-x-auto pb-2">
            {recommendations.map((rec) => {
              const busy = busyId === rec.id;
              return (
                <article
                  key={rec.id}
                  className="flex w-44 shrink-0 flex-col justify-between gap-2 rounded-xl border p-2.5"
                  style={{ backgroundColor: "var(--surface-muted)", borderColor: "var(--border)" }}
                >
                  <div className="space-y-1.5">
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img
                      src={
                        rec.image_url ||
                        getFoodImage([rec.name, rec.category, ...restaurant.cuisines], rec.external_id)
                      }
                      alt={rec.name}
                      onError={(e) => {
                        if (e.currentTarget.src !== FALLBACK_FOOD_IMG) {
                          e.currentTarget.src = FALLBACK_FOOD_IMG;
                        }
                      }}
                      className="h-24 w-full rounded-lg object-cover"
                    />
                    <span
                      className="inline-block rounded-full px-2 py-0.5 text-[10px] font-bold"
                      style={{ backgroundColor: "var(--brand-soft)", color: "var(--brand)" }}
                    >
                      {rec.reason}
                    </span>
                    <h3 className="line-clamp-1 text-xs font-bold">{rec.name}</h3>
                  </div>
                  <div className="flex items-center justify-between gap-2 pt-1">
                    <span className="tabular text-xs font-extrabold">
                      {formatINR(rec.price_paise)}
                    </span>
                    <button
                      type="button"
                      disabled={busy || !restaurant.is_open}
                      onClick={() => void handleAdd(rec.id)}
                      className="rounded-lg border bg-white px-3 py-1 text-[11px] font-extrabold uppercase shadow-sm transition hover:bg-zinc-50 disabled:opacity-50"
                      style={{ borderColor: "var(--border)", color: "#1BA672" }}
                    >
                      {busy ? "..." : "ADD"}
                    </button>
                  </div>
                </article>
              );
            })}
          </div>
        </section>
      )}

      {/* Sticky Bottom Cart Bar */}
      {cart && cart.item_count > 0 && (
        <div
          className="sticky bottom-20 z-20 flex items-center justify-between rounded-2xl px-5 py-3.5 text-white shadow-xl sm:bottom-4 sm:mr-36"
          style={{ backgroundColor: "#1BA672" }}
        >
          <div className="tabular text-sm font-bold">
            {cart.item_count} item(s) | {formatINR(cart.subtotal_paise)}
          </div>
          <Link href="/cart" className="text-xs font-extrabold uppercase tracking-wide underline">
            View Cart →
          </Link>
        </div>
      )}
    </div>
  );
}
