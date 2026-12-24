"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useEffect, useMemo, useState } from "react";
import { apiRequest, formatINR, getStoredToken } from "@/lib/api-client";
import { getSelectedCity, notifyCartUpdated } from "@/lib/events";
import { FALLBACK_FOOD_IMG, getFoodImage } from "@/lib/food-visuals";
import type { CartState, PaginatedRestaurants, RestaurantSummary } from "@/types/restaurant.types";

interface DishSearchHit {
  menu_item_id: string;
  dish_name: string;
  category: string | null;
  price_paise: number;
  diet_type: string;
  is_jain_friendly: boolean;
  restaurant_id: string;
  restaurant_name: string;
  restaurant_area: string | null;
  restaurant_city: string;
  restaurant_rating: number;
  restaurant_is_open: boolean;
  dish_image_url?: string | null;
}

const POPULAR_TAGS = [
  { label: "Paneer", query: "Paneer", hint: "north indian" },
  { label: "Biryani", query: "Biryani", hint: "biryani" },
  { label: "Dosa", query: "Dosa", hint: "south indian" },
  { label: "Chaat", query: "Chaat", hint: "street food" },
  { label: "Noodles", query: "Noodles", hint: "chinese" },
  { label: "Coffee", query: "Coffee", hint: "cafe" },
  { label: "Sweets", query: "Lassi", hint: "desserts" },
];

export default function SearchPage() {
  const router = useRouter();
  const [city, setCity] = useState("Prayagraj");
  const [input, setInput] = useState("");
  const [submittedQuery, setSubmittedQuery] = useState("");
  const [activeTab, setActiveTab] = useState<"restaurants" | "dishes">("restaurants");
  const [dietFilter, setDietFilter] = useState<"" | "veg" | "jain" | "eggetarian" | "nonveg">("");
  const [sortBy, setSortBy] = useState<"rating" | "price_asc" | "popular">("rating");
  const [minRating, setMinRating] = useState<string>("");

  const [dishSuggestions, setDishSuggestions] = useState<DishSearchHit[]>([]);
  const [restaurantSuggestions, setRestaurantSuggestions] = useState<RestaurantSummary[]>([]);
  const [loadingSuggestions, setLoadingSuggestions] = useState(false);

  const [resultRestaurants, setResultRestaurants] = useState<RestaurantSummary[]>([]);
  const [resultDishes, setResultDishes] = useState<DishSearchHit[]>([]);
  const [loadingResults, setLoadingResults] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [addingId, setAddingId] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);

  useEffect(() => {
    setCity(getSelectedCity());
    const onCity = () => setCity(getSelectedCity());
    window.addEventListener("twiggy:city-updated", onCity);
    return () => window.removeEventListener("twiggy:city-updated", onCity);
  }, []);

  // Hydrate initial search query & filters from URL query parameters on mount.
  useEffect(() => {
    if (typeof window === "undefined") return;
    const sp = new URLSearchParams(window.location.search);
    const urlQ = (sp.get("q") || "").trim();
    const rawDiet = (sp.get("diet") || "").toLowerCase();
    const validDiets = new Set(["veg", "jain", "eggetarian", "nonveg"]);
    const urlDiet = validDiets.has(rawDiet)
      ? (rawDiet as "veg" | "jain" | "eggetarian" | "nonveg")
      : "";
    const urlSort =
      sp.get("sort") === "price_asc" || sp.get("sort") === "popular"
        ? (sp.get("sort") as "price_asc" | "popular")
        : "rating";
    const rawRating = sp.get("min_rating") || "";
    const urlMinRating = ["3.5", "4", "4.0", "4.5"].includes(rawRating)
      ? rawRating === "4"
        ? "4.0"
        : rawRating
      : "";
    const urlTab = sp.get("tab") === "dishes" ? "dishes" : sp.get("tab") === "restaurants" ? "restaurants" : undefined;
    setDietFilter(urlDiet);
    setSortBy(urlSort);
    setMinRating(urlMinRating);
    if (urlQ) {
      void runFullSearch(urlQ, urlTab, {
        diet: urlDiet,
        sort: urlSort,
        minRating: urlMinRating,
      });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Live categorical suggestions while typing (cleared once a query is committed)
  useEffect(() => {
    const q = input.trim();
    if (!q || q.length < 2 || q === submittedQuery) {
      setDishSuggestions([]);
      setRestaurantSuggestions([]);
      setLoadingSuggestions(false);
      return;
    }

    const timer = setTimeout(() => {
      setLoadingSuggestions(true);
      const dishParams = new URLSearchParams({ query: q, city, open_only: "true", limit: "12" });
      const restParams = new URLSearchParams({ query: q, city, open_only: "true", limit: "4" });
      Promise.all([
        apiRequest<DishSearchHit[]>(`/api/v1/restaurants/dishes/search?${dishParams.toString()}`),
        apiRequest<PaginatedRestaurants>(`/api/v1/restaurants?${restParams.toString()}`),
      ])
        .then(([dishes, rests]) => {
          setDishSuggestions(dishes);
          setRestaurantSuggestions(rests.items);
        })
        .catch(() => {
          setDishSuggestions([]);
          setRestaurantSuggestions([]);
        })
        .finally(() => setLoadingSuggestions(false));
    }, 220);

    return () => clearTimeout(timer);
  }, [input, city, submittedQuery]);

  // Deduplicate dish names for crisp Swiggy-style suggestion rows
  const uniqueDishSuggestions = useMemo(() => {
    const seen = new Set<string>();
    const out: DishSearchHit[] = [];
    for (const hit of dishSuggestions) {
      const key = hit.dish_name.trim().toLowerCase();
      if (!seen.has(key)) {
        seen.add(key);
        out.push(hit);
      }
      if (out.length >= 6) break;
    }
    return out;
  }, [dishSuggestions]);

  async function runFullSearch(
    query: string,
    preferredTab?: "restaurants" | "dishes",
    overrides?: {
      diet?: "" | "veg" | "jain" | "eggetarian" | "nonveg";
      sort?: "rating" | "price_asc" | "popular";
      minRating?: string;
    },
  ) {
    const q = query.trim();
    if (!q) return;
    const effDiet = overrides?.diet !== undefined ? overrides.diet : dietFilter;
    const effSort = overrides?.sort !== undefined ? overrides.sort : sortBy;
    const effMinRating = overrides?.minRating !== undefined ? overrides.minRating : minRating;

    setInput(q);
    setSubmittedQuery(q);
    setDishSuggestions([]);
    setRestaurantSuggestions([]);
    setLoadingResults(true);
    setSearchError(null);
    if (preferredTab) {
      setActiveTab(preferredTab);
    }

    if (typeof window !== "undefined") {
      const urlParams = new URLSearchParams();
      urlParams.set("q", q);
      if (preferredTab) urlParams.set("tab", preferredTab);
      if (effDiet) urlParams.set("diet", effDiet);
      if (effSort !== "rating") urlParams.set("sort", effSort);
      if (effMinRating) urlParams.set("min_rating", effMinRating);
      window.history.replaceState(null, "", `/search?${urlParams.toString()}`);
    }

    try {
      const restParams = new URLSearchParams({
        query: q,
        city,
        open_only: "true",
        sort_by: effSort,
        limit: "24",
      });
      const dishParams = new URLSearchParams({ query: q, city, open_only: "true", limit: "20" });
      if (effDiet) {
        restParams.set("diet", effDiet);
        dishParams.set("diet", effDiet);
      }
      if (effMinRating) {
        restParams.set("min_rating", effMinRating);
      }
      const [rests, dishes] = await Promise.all([
        apiRequest<PaginatedRestaurants>(`/api/v1/restaurants?${restParams.toString()}`),
        apiRequest<DishSearchHit[]>(`/api/v1/restaurants/dishes/search?${dishParams.toString()}`),
      ]);
      setResultRestaurants(rests.items);
      setResultDishes(dishes);
      if (!preferredTab) {
        setActiveTab(dishes.length > 0 ? "dishes" : "restaurants");
      }
    } catch (err) {
      setResultRestaurants([]);
      setResultDishes([]);
      setSearchError(err instanceof Error ? err.message : "Search failed. Please try again.");
    } finally {
      setLoadingResults(false);
    }
  }

  // Build map of restaurants that genuinely have a matching dish in resultDishes.
  const matchedDishByRestaurant = useMemo(() => {
    const map = new Map<string, string>();
    for (const d of resultDishes) {
      if (!map.has(d.restaurant_id)) {
        map.set(d.restaurant_id, d.dish_name);
      }
    }
    return map;
  }, [resultDishes]);

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    void runFullSearch(input);
  }

  async function quickAddDish(menuItemId: string, dishName: string) {
    if (!getStoredToken()) {
      router.push("/login");
      return;
    }
    setAddingId(menuItemId);
    setToast(null);
    try {
      await apiRequest<CartState>("/api/v1/cart/items", {
        method: "POST",
        body: JSON.stringify({ menu_item_id: menuItemId, quantity: 1 }),
      });
      notifyCartUpdated();
      setToast(`Added ${dishName} to cart`);
    } catch (err) {
      setToast(err instanceof Error ? err.message : "Could not add item");
    } finally {
      setAddingId(null);
    }
  }

  const showingSuggestions = input.trim().length >= 2 && input.trim() !== submittedQuery;

  function handleTabSwitch(tab: "restaurants" | "dishes") {
    setActiveTab(tab);
    if (typeof window !== "undefined") {
      const sp = new URLSearchParams(window.location.search);
      sp.set("tab", tab);
      window.history.replaceState(null, "", `/search?${sp.toString()}`);
    }
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      {/* Top Swiggy-style Search Input */}
      <form onSubmit={handleSubmit} className="relative flex items-center gap-2">
        <Link
          href="/"
          aria-label="Back to home"
          className="inline-flex h-12 w-10 shrink-0 items-center justify-center rounded-xl border text-base font-bold"
          style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
        >
          ←
        </Link>
        <div className="relative flex-1">
          <input
            type="text"
            autoFocus
            value={input}
            onChange={(e) => {
              setInput(e.target.value);
              if (!e.target.value.trim()) {
                setSubmittedQuery("");
                setResultRestaurants([]);
                setResultDishes([]);
              }
            }}
            placeholder={`Search for restaurants and food in ${city}...`}
            className="h-12 w-full rounded-xl border pl-4 pr-20 text-sm font-medium sm:text-base"
            style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
          />
          {input ? (
            <button
              type="button"
              onClick={() => {
                setInput("");
                setSubmittedQuery("");
                setResultRestaurants([]);
                setResultDishes([]);
              }}
              className="absolute right-3 top-1/2 -translate-y-1/2 text-xs font-bold"
              style={{ color: "var(--text-muted)" }}
            >
              Clear
            </button>
          ) : null}
        </div>
      </form>

      {toast && (
        <div
          className="flex items-center justify-between rounded-xl px-4 py-2.5 text-xs font-semibold"
          style={{ backgroundColor: "var(--brand-soft)", color: "var(--brand)" }}
        >
          <span>{toast}</span>
          <Link href="/cart" className="underline">
            View Cart →
          </Link>
        </div>
      )}

      {/* State 1: Empty input -> Popular Cuisines */}
      {!input.trim() && (
        <section className="space-y-4">
          <h1 className="text-lg font-extrabold tracking-tight">Popular Cuisines in {city}</h1>
          <div className="flex gap-4 overflow-x-auto pb-2">
            {POPULAR_TAGS.map((tag) => (
              <button
                key={tag.label}
                type="button"
                onClick={() => void runFullSearch(tag.query, "dishes")}
                className="flex shrink-0 flex-col items-center gap-2 text-center"
              >
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={getFoodImage([tag.hint], tag.label)}
                  alt={tag.label}
                  className="h-20 w-20 rounded-full object-cover shadow-sm transition hover:scale-105"
                />
                <span className="text-xs font-semibold">{tag.label}</span>
              </button>
            ))}
          </div>
        </section>
      )}

      {/* State 2: Typing -> Swiggy-style Categorical Suggestions */}
      {showingSuggestions && (
        <section
          className="divide-y rounded-2xl border p-2 shadow-sm"
          style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
        >
          {loadingSuggestions ? (
            <div className="p-4 text-sm" style={{ color: "var(--text-muted)" }}>
              Searching dishes and kitchens in {city}...
            </div>
          ) : uniqueDishSuggestions.length === 0 && restaurantSuggestions.length === 0 ? (
            <button
              type="button"
              onClick={() => void runFullSearch(input)}
              className="flex w-full items-center justify-between px-4 py-3 text-left text-sm font-medium hover:bg-black/5"
            >
              <span>Search &ldquo;{input.trim()}&rdquo; across all kitchens in {city}</span>
              <span className="text-xs font-bold" style={{ color: "var(--brand)" }}>
                Search →
              </span>
            </button>
          ) : (
            <>
              {uniqueDishSuggestions.map((hit) => (
                <button
                  key={`sug-dish-${hit.menu_item_id}`}
                  type="button"
                  onClick={() => void runFullSearch(hit.dish_name, "dishes")}
                  className="flex w-full items-center justify-between gap-3 px-3 py-3 text-left transition hover:bg-black/5"
                >
                  <div className="flex min-w-0 items-center gap-3.5">
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img
                      src={getFoodImage([hit.dish_name, hit.category], hit.menu_item_id)}
                      alt={hit.dish_name}
                      onError={(e) => {
                        e.currentTarget.src = FALLBACK_FOOD_IMG;
                      }}
                      className="h-14 w-14 shrink-0 rounded-xl object-cover"
                    />
                    <div className="min-w-0">
                      <div className="truncate text-sm font-bold">{hit.dish_name}</div>
                      <div className="text-xs" style={{ color: "var(--text-muted)" }}>
                        Dish · Tap to view all restaurants serving this
                      </div>
                    </div>
                  </div>
                  <span className="text-xs font-bold" style={{ color: "var(--brand)" }}>
                    →
                  </span>
                </button>
              ))}

              {restaurantSuggestions.map((rest) => (
                <Link
                  key={`sug-rest-${rest.id}`}
                  href={`/restaurants/${rest.id}`}
                  className="flex items-center justify-between gap-3 px-3 py-3 transition hover:bg-black/5"
                >
                  <div className="flex min-w-0 items-center gap-3.5">
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img
                      src={getFoodImage(rest.cuisines, rest.external_id)}
                      alt={rest.name}
                      onError={(e) => {
                        e.currentTarget.src = FALLBACK_FOOD_IMG;
                      }}
                      className="h-14 w-14 shrink-0 rounded-xl object-cover"
                    />
                    <div className="min-w-0">
                      <div className="truncate text-sm font-bold">{rest.name}</div>
                      <div className="truncate text-xs" style={{ color: "var(--text-muted)" }}>
                        Restaurant · ★ {rest.rating.toFixed(1)} ·{" "}
                        {rest.area ? `${rest.area}, ${rest.city}` : rest.city}
                      </div>
                    </div>
                  </div>
                  <span className="text-xs font-semibold" style={{ color: "var(--text-muted)" }}>
                    Menu →
                  </span>
                </Link>
              ))}
            </>
          )}
        </section>
      )}

      {/* State 3: Committed Search -> Categorical Tabs (Restaurants | Dishes) */}
      {submittedQuery && !showingSuggestions && (
        <section className="space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b pb-3" style={{ borderColor: "var(--border)" }}>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => handleTabSwitch("restaurants")}
                className="rounded-full px-5 py-2 text-xs font-bold transition sm:text-sm"
                style={{
                  backgroundColor: activeTab === "restaurants" ? "var(--brand)" : "var(--surface)",
                  color: activeTab === "restaurants" ? "#ffffff" : "var(--text)",
                  border: "1px solid var(--border)",
                }}
              >
                Restaurants ({resultRestaurants.length})
              </button>
              <button
                type="button"
                onClick={() => handleTabSwitch("dishes")}
                className="rounded-full px-5 py-2 text-xs font-bold transition sm:text-sm"
                style={{
                  backgroundColor: activeTab === "dishes" ? "var(--brand)" : "var(--surface)",
                  color: activeTab === "dishes" ? "#ffffff" : "var(--text)",
                  border: "1px solid var(--border)",
                }}
              >
                Dishes ({resultDishes.length})
              </button>
            </div>
            <span className="text-xs" style={{ color: "var(--text-muted)" }}>
              Results for &ldquo;{submittedQuery}&rdquo; in {city}
            </span>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {(
              [
                { key: "", label: "All Diets" },
                { key: "veg", label: "Veg" },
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
                  onClick={() => {
                    setDietFilter(opt.key);
                    void runFullSearch(submittedQuery, activeTab, { diet: opt.key });
                  }}
                  className="rounded-full border px-3 py-1 text-xs font-semibold transition"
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
            <select
              aria-label="Filter by minimum rating"
              value={minRating}
              onChange={(e) => {
                const next = e.target.value;
                setMinRating(next);
                void runFullSearch(submittedQuery, activeTab, { minRating: next });
              }}
              className="rounded-full border px-3 py-1 text-xs font-semibold"
              style={{
                backgroundColor: minRating ? "var(--brand-soft)" : "var(--surface)",
                borderColor: minRating ? "var(--brand)" : "var(--border)",
                color: minRating ? "var(--brand)" : "var(--text)",
              }}
            >
              <option value="">Rating: Any</option>
              <option value="3.5">Rating: 3.5+ ★</option>
              <option value="4.0">Rating: 4.0+ ★</option>
              <option value="4.5">Rating: 4.5+ ★</option>
            </select>
            <select
              aria-label="Sort search results"
              value={sortBy}
              onChange={(e) => {
                const next = e.target.value as "rating" | "price_asc" | "popular";
                setSortBy(next);
                void runFullSearch(submittedQuery, activeTab, { sort: next });
              }}
              className="rounded-full border px-3 py-1 text-xs font-semibold"
              style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
            >
              <option value="rating">Sort: Rating</option>
              <option value="popular">Sort: Popular</option>
              <option value="price_asc">Sort: Price Low</option>
            </select>
            {(dietFilter || minRating || sortBy !== "rating") && (
              <button
                type="button"
                onClick={() => {
                  setDietFilter("");
                  setMinRating("");
                  setSortBy("rating");
                  void runFullSearch(submittedQuery, activeTab, { diet: "", minRating: "", sort: "rating" });
                }}
                className="rounded-full px-3 py-1 text-xs font-bold underline"
                style={{ color: "var(--brand)" }}
              >
                Clear Filters
              </button>
            )}
          </div>

          {searchError && (
            <div
              className="rounded-xl px-4 py-3 text-sm"
              style={{ backgroundColor: "var(--danger-soft)", color: "var(--danger)" }}
            >
              {searchError}
            </div>
          )}

          {loadingResults ? (
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="skeleton h-32 rounded-2xl" />
              <div className="skeleton h-32 rounded-2xl" />
            </div>
          ) : activeTab === "restaurants" ? (
            resultRestaurants.length === 0 ? (
              <div
                className="rounded-2xl border p-8 text-center text-sm"
                style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
              >
                No restaurants found for &ldquo;{submittedQuery}&rdquo; in {city}.
              </div>
            ) : (
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                {resultRestaurants.map((rest) => {
                  const eta = rest.estimated_delivery_minutes ?? rest.avg_prep_time_minutes + 12;
                  const dishParam = submittedQuery
                    ? `?dish=${encodeURIComponent(submittedQuery)}`
                    : "";
                  return (
                    <Link
                      key={rest.id}
                      href={`/restaurants/${rest.id}${dishParam}`}
                      className="flex min-w-0 gap-4 overflow-hidden rounded-2xl border p-4 shadow-sm transition hover:shadow-md"
                      style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
                    >
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      <img
                        src={rest.image_url || getFoodImage(rest.cuisines, rest.external_id)}
                        alt={rest.name}
                        onError={(e) => {
                          e.currentTarget.src = FALLBACK_FOOD_IMG;
                        }}
                        className="h-24 w-24 shrink-0 rounded-xl object-cover"
                      />
                      <div className="min-w-0 flex-1 space-y-1">
                        <h3 className="truncate text-base font-bold">{rest.name}</h3>
                        <div className="tabular text-xs font-bold" style={{ color: "#1BA672" }}>
                          ★ {rest.rating > 0 ? rest.rating.toFixed(1) : "Unrated"} · {eta} mins
                          {rest.price_for_two_paise > 0
                            ? ` · ${formatINR(rest.price_for_two_paise)} for two`
                            : ""}
                        </div>
                        <p className="truncate text-xs" style={{ color: "var(--text-muted)" }}>
                          {rest.cuisines.join(", ")}
                        </p>
                        <p className="truncate text-xs" style={{ color: "var(--text-muted)" }}>
                          {rest.area ? `${rest.area}, ${rest.city}` : rest.city}
                        </p>
                        {matchedDishByRestaurant.has(rest.id) && (
                          <span
                            className="inline-block max-w-full truncate rounded-full px-2 py-0.5 text-[10px] font-bold"
                            style={{ backgroundColor: "var(--brand-soft)", color: "var(--brand)" }}
                          >
                            Serves &ldquo;{matchedDishByRestaurant.get(rest.id)}&rdquo; →
                          </span>
                        )}
                      </div>
                    </Link>
                  );
                })}
              </div>
            )
          ) : resultDishes.length === 0 ? (
            <div
              className="rounded-2xl border p-8 text-center text-sm"
              style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
            >
              No dishes matching &ldquo;{submittedQuery}&rdquo; in {city}.
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              {resultDishes.map((dish) => (
                <article
                  key={dish.menu_item_id}
                  className="flex min-w-0 flex-col justify-between gap-3 overflow-hidden rounded-2xl border p-4 shadow-sm"
                  style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
                >
                  <div className="flex items-center justify-between gap-2 border-b pb-2 text-xs" style={{ borderColor: "var(--border)" }}>
                    <Link
                      href={`/restaurants/${dish.restaurant_id}?dish=${encodeURIComponent(dish.dish_name)}`}
                      className="min-w-0 truncate font-bold hover:underline"
                    >
                      By {dish.restaurant_name} · ★{" "}
                      {dish.restaurant_rating > 0 ? dish.restaurant_rating.toFixed(1) : "Unrated"}
                    </Link>
                    <Link
                      href={`/restaurants/${dish.restaurant_id}?dish=${encodeURIComponent(dish.dish_name)}`}
                      className="shrink-0 pl-2 font-semibold"
                      style={{ color: "var(--brand)" }}
                    >
                      Menu →
                    </Link>
                  </div>

                  <div className="flex items-center justify-between gap-3">
                    <div className="min-w-0 space-y-1">
                      <h3 className="truncate text-sm font-bold">{dish.dish_name}</h3>
                      <p className="tabular text-sm font-extrabold">{formatINR(dish.price_paise)}</p>
                      <span className="text-[11px] uppercase" style={{ color: "var(--text-muted)" }}>
                        {dish.is_jain_friendly && dish.diet_type.toLowerCase() === "jain"
                          ? "Jain"
                          : `${dish.diet_type}${dish.is_jain_friendly ? " · Jain" : ""}`}
                      </span>
                    </div>

                    <div className="flex shrink-0 flex-col items-center gap-1.5">
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      <img
                        src={
                          dish.dish_image_url ||
                          getFoodImage([dish.dish_name, dish.category], dish.menu_item_id)
                        }
                        alt={dish.dish_name}
                        onError={(e) => {
                          e.currentTarget.src = FALLBACK_FOOD_IMG;
                        }}
                        className="h-20 w-24 rounded-xl object-cover"
                      />
                      <button
                        type="button"
                        disabled={addingId === dish.menu_item_id}
                        onClick={() => void quickAddDish(dish.menu_item_id, dish.dish_name)}
                        className="w-full rounded-lg border bg-white py-1 text-xs font-extrabold shadow-sm transition hover:bg-zinc-50 disabled:opacity-50"
                        style={{ borderColor: "var(--border)", color: "#1BA672" }}
                      >
                        {addingId === dish.menu_item_id ? "..." : "ADD"}
                      </button>
                    </div>
                  </div>
                </article>
              ))}
            </div>
          )}
        </section>
      )}
    </div>
  );
}
