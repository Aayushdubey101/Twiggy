"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { apiRequest, formatINR } from "@/lib/api-client";
import { getSearchQuery, getSelectedCity, openGeniePopup, setSearchQuery } from "@/lib/events";
import { FALLBACK_FOOD_IMG, getFoodImage } from "@/lib/food-visuals";
import type { PaginatedRestaurants, RestaurantSummary } from "@/types/restaurant.types";

const FOOD_PLATES = [
  { label: "All", value: "", cuisineKey: "north indian" },
  { label: "North Indian", value: "North Indian", cuisineKey: "north indian" },
  { label: "Biryani", value: "Biryani", cuisineKey: "biryani" },
  { label: "South Indian", value: "South Indian", cuisineKey: "south indian" },
  { label: "Chinese", value: "Chinese", cuisineKey: "chinese" },
  { label: "Street Food", value: "Street Food", cuisineKey: "street food" },
  { label: "Mughlai", value: "Mughlai", cuisineKey: "mughlai" },
  { label: "Cafe", value: "Cafe", cuisineKey: "cafe" },
  { label: "Desserts & Bakery", value: "Bakery", cuisineKey: "desserts" },
];

function formatLocation(area: string | null | undefined, city: string): string {
  const cleanCity = city.trim();
  const cleanArea = (area ?? "").trim();
  if (!cleanArea || cleanArea.toLowerCase() === cleanCity.toLowerCase()) {
    return cleanCity;
  }
  const titledArea = cleanArea.charAt(0).toUpperCase() + cleanArea.slice(1);
  return `${titledArea}, ${cleanCity}`;
}

function RestaurantCard({ rest }: { rest: RestaurantSummary }) {
  const imageUrl = rest.image_url || getFoodImage(rest.cuisines, rest.external_id);
  const eta = rest.estimated_delivery_minutes ?? rest.avg_prep_time_minutes + 12;

  return (
    <Link href={`/restaurants/${rest.id}`} className="group block space-y-2.5">
      <div className="relative aspect-[16/10] w-full overflow-hidden rounded-2xl bg-zinc-200">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img
          src={imageUrl}
          alt={rest.name}
          loading="lazy"
          onError={(e) => {
            if (e.currentTarget.src !== FALLBACK_FOOD_IMG) {
              e.currentTarget.src = FALLBACK_FOOD_IMG;
            }
          }}
          className="h-full w-full object-cover transition duration-300 group-hover:scale-105"
          style={{ filter: rest.is_open ? "none" : "grayscale(75%)" }}
        />
        <div
          className="absolute inset-x-0 bottom-0 flex items-end justify-between p-3.5 text-white"
          style={{
            background: "linear-gradient(180deg, transparent 10%, rgba(0,0,0,0.84) 100%)",
          }}
        >
          <span className="tabular text-xs font-extrabold uppercase tracking-wide">
            {rest.price_for_two_paise > 0
              ? `${formatINR(rest.price_for_two_paise)} FOR TWO`
              : rest.city.toUpperCase()}
          </span>
          {!rest.is_open && (
            <span className="rounded bg-red-600 px-2 py-0.5 text-[10px] font-bold uppercase">
              CLOSED
            </span>
          )}
        </div>
      </div>

      <div className="space-y-0.5 px-1">
        <h3 className="line-clamp-1 text-lg font-bold tracking-tight">{rest.name}</h3>
        <div className="flex items-center gap-1.5 text-sm font-semibold">
          <span
            className="inline-flex h-4 w-4 items-center justify-center rounded-full text-[10px] text-white"
            style={{ backgroundColor: rest.rating > 0 ? "#1BA672" : "#6b7280" }}
          >
            ★
          </span>
          <span className="tabular">{rest.rating > 0 ? rest.rating.toFixed(1) : "Unrated"}</span>
          <span>•</span>
          <span className="tabular">{eta} mins</span>
        </div>
        <p className="line-clamp-1 text-sm" style={{ color: "var(--text-muted)" }}>
          {rest.cuisines.join(", ")}
        </p>
        <p className="line-clamp-1 text-xs" style={{ color: "var(--text-muted)" }}>
          {formatLocation(rest.area, rest.city)}
        </p>
      </div>
    </Link>
  );
}

export default function HomePage() {
  const [city, setCity] = useState("Prayagraj");
  const [activeQuery, setActiveQuery] = useState("");
  const [cuisine, setCuisine] = useState("");
  const [dietFilter, setDietFilter] = useState<"" | "veg" | "jain" | "eggetarian" | "nonveg">("");
  const [minRating, setMinRating] = useState<string>("");
  const [under600, setUnder600] = useState(false);
  const [openOnly, setOpenOnly] = useState(true);

  const [restaurants, setRestaurants] = useState<RestaurantSummary[]>([]);
  const [topChains, setTopChains] = useState<RestaurantSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [contextual, setContextual] = useState<{
    time_slot: string;
    weather_note: string | null;
    suggested_queries: string[];
  } | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [cityHydrated, setCityHydrated] = useState(false);

  const mindScrollRef = useRef<HTMLDivElement>(null);
  const chainsScrollRef = useRef<HTMLDivElement>(null);
  const reqIdRef = useRef(0);
  const abortRef = useRef<AbortController | null>(null);

  const fetchRestaurants = useCallback(
    async (offset = 0, append = false) => {
      if (!append) {
        abortRef.current?.abort();
      }
      const controller = new AbortController();
      if (!append) {
        abortRef.current = controller;
      }
      const reqId = ++reqIdRef.current;
      if (append) {
        setLoadingMore(true);
      } else {
        setLoading(true);
      }
      setError(null);
      const params = new URLSearchParams();
      params.set("city", city);
      params.set("open_only", String(openOnly));
      params.set("limit", "24");
      params.set("offset", String(offset));
      if (activeQuery.trim()) {
        params.set("query", activeQuery.trim());
      }
      if (cuisine) {
        params.set("cuisine", cuisine);
      }
      if (dietFilter) {
        params.set("diet", dietFilter);
      }
      if (minRating) {
        params.set("min_rating", minRating);
      }
      if (under600) {
        params.set("max_price_for_two_paise", "60000");
      }

      try {
        const data = await apiRequest<PaginatedRestaurants>(
          `/api/v1/restaurants?${params.toString()}`,
          { cache: "no-store", signal: controller.signal },
        );
        if (reqId !== reqIdRef.current) return;
        setRestaurants((prev) => {
          if (!append) return data.items;
          const seen = new Set(prev.map((r) => r.id));
          return [...prev, ...data.items.filter((r) => !seen.has(r.id))];
        });
        setTotal(data.pagination.total);
      } catch (err) {
        if (controller.signal.aborted) return;
        if (reqId !== reqIdRef.current) return;
        setError(err instanceof Error ? err.message : "Failed to load restaurants");
      } finally {
        if (reqId === reqIdRef.current && !controller.signal.aborted) {
          setLoading(false);
          setLoadingMore(false);
        }
      }
    },
    [city, activeQuery, cuisine, dietFilter, minRating, under600, openOnly],
  );

  useEffect(() => {
    setCity(getSelectedCity());
    setActiveQuery(getSearchQuery());
    setCityHydrated(true);

    const onCity = () => {
      const next = getSelectedCity();
      setCity(next);
    };
    const onSearch = () => setActiveQuery(getSearchQuery());
    window.addEventListener("twiggy:city-updated", onCity);
    window.addEventListener("twiggy:search-updated", onSearch);
    return () => {
      window.removeEventListener("twiggy:city-updated", onCity);
      window.removeEventListener("twiggy:search-updated", onSearch);
      abortRef.current?.abort();
    };
  }, []);

  useEffect(() => {
    if (!cityHydrated) return;
    void fetchRestaurants(0, false);
  }, [cityHydrated, fetchRestaurants]);

  // Keep Top Restaurant Chains synced with city AND selected cuisine plate.
  useEffect(() => {
    if (!cityHydrated) return;
    let cancelled = false;
    const params = new URLSearchParams({ city, open_only: "true", limit: "8" });
    if (cuisine) {
      params.set("cuisine", cuisine);
    }
    void apiRequest<PaginatedRestaurants>(`/api/v1/restaurants?${params.toString()}`, {
      cache: "no-store",
    })
      .then((data) => {
        if (!cancelled) setTopChains(data.items);
      })
      .catch(() => {
        if (!cancelled) setTopChains([]);
      });
    void apiRequest<{
      time_slot: string;
      weather_note: string | null;
      suggested_queries: string[];
    }>(`/api/v1/suggestions/contextual?city=${encodeURIComponent(city)}`)
      .then((data) => {
        if (!cancelled) setContextual(data);
      })
      .catch(() => {
        if (!cancelled) setContextual(null);
      });
    return () => {
      cancelled = true;
    };
  }, [cityHydrated, city, cuisine]);

  const hasActiveFilters = Boolean(
    cuisine || dietFilter || minRating || under600 || !openOnly || activeQuery.trim(),
  );

  function clearAllFilters() {
    setCuisine("");
    setDietFilter("");
    setMinRating("");
    setUnder600(false);
    setOpenOnly(true);
    if (activeQuery.trim()) {
      setSearchQuery("");
    }
  }

  function scrollRow(ref: React.RefObject<HTMLDivElement | null>, dir: -1 | 1) {
    ref.current?.scrollBy({ left: dir * 380, behavior: "smooth" });
  }

  return (
    <div className="space-y-8">
      {/* Swiggy-inspired Hero Banner */}
      <section
        className="relative overflow-hidden rounded-3xl p-6 text-white shadow-sm sm:p-8 lg:p-10"
        style={{
          background: "linear-gradient(135deg, #1d5737 0%, #246b43 55%, #16442b 100%)",
        }}
      >
        <div className="grid items-center gap-6 lg:grid-cols-12">
          <div className="space-y-3 lg:col-span-7">
            <span
              className="inline-block rounded-full px-3 py-1 text-xs font-bold uppercase tracking-wide"
              style={{ backgroundColor: "var(--amber)", color: "#18181b" }}
            >
              Delivering live across {city}
            </span>
            <h1 className="text-2xl font-extrabold tracking-tight sm:text-4xl">
              Order food. Discover the best restaurants in {city}.
            </h1>
            <p className="max-w-2xl text-sm text-white/85 sm:text-base">
              Browse top-rated kitchens directly or open <strong>Genie AI</strong> in the bottom
              corner for diet-safe, allergen-checked, budget-aware ordering.
            </p>
          </div>

          <div className="grid gap-3 sm:grid-cols-2 lg:col-span-5">
            <button
              type="button"
              onClick={() => setDietFilter((p) => (p === "veg" ? "" : "veg"))}
              className="rounded-2xl bg-white p-4 text-left text-zinc-900 shadow transition hover:-translate-y-0.5"
            >
              <div className="text-xs font-extrabold uppercase tracking-wide" style={{ color: "#1d5737" }}>
                FOOD DELIVERY
              </div>
              <div className="mt-1 text-base font-bold">Pure Veg &amp; Jain</div>
              <div className="mt-1 whitespace-nowrap text-xs text-zinc-600">
                Strict diet &amp; allergen guardrails →
              </div>
            </button>

            <button
              type="button"
              onClick={openGeniePopup}
              className="rounded-2xl bg-white p-4 text-left text-zinc-900 shadow transition hover:-translate-y-0.5"
            >
              <div className="text-xs font-extrabold uppercase tracking-wide" style={{ color: "#b45309" }}>
                TWIGGY GENIE AI
              </div>
              <div className="mt-1 text-base font-bold">Order by Chat</div>
              <div className="mt-1 whitespace-nowrap text-xs text-zinc-600">
                Ask for dishes, moods &amp; budgets →
              </div>
            </button>
          </div>
        </div>
      </section>

      {contextual && contextual.suggested_queries.length > 0 && (
        <section
          className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border px-4 py-3 text-xs"
          style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
        >
          <div className="space-y-0.5">
            <span className="font-bold uppercase tracking-wide" style={{ color: "var(--brand)" }}>
              {contextual.time_slot} Picks
            </span>
            {contextual.weather_note && (
              <p style={{ color: "var(--text-muted)" }}>{contextual.weather_note}</p>
            )}
          </div>
          <div className="flex flex-wrap gap-1.5">
            {contextual.suggested_queries.map((q) => (
              <Link
                key={q}
                href={`/search?q=${encodeURIComponent(q)}&tab=dishes`}
                className="rounded-full border px-3 py-1 font-semibold transition hover:border-[var(--brand)] hover:text-[var(--brand)]"
                style={{ borderColor: "var(--border)", backgroundColor: "var(--surface-muted)" }}
              >
                {q} →
              </Link>
            ))}
          </div>
        </section>
      )}

      {activeQuery && (
        <div
          className="flex items-center justify-between rounded-xl border px-4 py-2.5 text-sm"
          style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
        >
          <span>
            Showing results for <strong>&ldquo;{activeQuery}&rdquo;</strong> in {city}
          </span>
          <button
            type="button"
            onClick={() => setSearchQuery("")}
            className="text-xs font-bold underline"
            style={{ color: "var(--brand)" }}
          >
            Clear search
          </button>
        </div>
      )}

      {/* What's on your mind? Circular Food Plates */}
      <section className="space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-xl font-extrabold tracking-tight sm:text-2xl">
            What&apos;s on your mind?
          </h2>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={() => scrollRow(mindScrollRef, -1)}
              aria-label="Scroll categories left"
              className="inline-flex h-9 w-9 items-center justify-center rounded-full border text-sm font-bold"
              style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
            >
              ←
            </button>
            <button
              type="button"
              onClick={() => scrollRow(mindScrollRef, 1)}
              aria-label="Scroll categories right"
              className="inline-flex h-9 w-9 items-center justify-center rounded-full border text-sm font-bold"
              style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
            >
              →
            </button>
          </div>
        </div>

        <div ref={mindScrollRef} className="flex gap-6 overflow-x-auto pb-2 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
          {FOOD_PLATES.map((plate) => {
            const active = cuisine === plate.value;
            return (
              <button
                key={plate.label}
                type="button"
                onClick={() => setCuisine(plate.value)}
                className="flex shrink-0 flex-col items-center gap-2 text-center"
              >
                <div
                  className="h-24 w-24 overflow-hidden rounded-full border-2 transition sm:h-28 sm:w-28"
                  style={{
                    borderColor: active ? "var(--brand)" : "transparent",
                    transform: active ? "scale(1.04)" : "none",
                  }}
                >
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={getFoodImage([plate.cuisineKey], plate.label)}
                    alt={plate.label}
                    className="h-full w-full object-cover"
                  />
                </div>
                <span
                  className="text-xs font-semibold sm:text-sm"
                  style={{ color: active ? "var(--brand)" : "var(--text)" }}
                >
                  {plate.label}
                </span>
              </button>
            );
          })}
        </div>
      </section>

      <hr style={{ borderColor: "var(--border)" }} />

      {/* Top Restaurant Chains Horizontal Carousel */}
      {!loading && topChains.length > 0 && (
        <>
          <section className="space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-xl font-extrabold tracking-tight sm:text-2xl">
                {cuisine ? `Top ${cuisine} spots in ${city}` : `Top restaurant chains in ${city}`}
              </h2>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => scrollRow(chainsScrollRef, -1)}
                  aria-label="Scroll chains left"
                  className="inline-flex h-9 w-9 items-center justify-center rounded-full border text-sm font-bold"
                  style={{
                    backgroundColor: "var(--surface)",
                    borderColor: "var(--border)",
                  }}
                >
                  ←
                </button>
                <button
                  type="button"
                  onClick={() => scrollRow(chainsScrollRef, 1)}
                  aria-label="Scroll chains right"
                  className="inline-flex h-9 w-9 items-center justify-center rounded-full border text-sm font-bold"
                  style={{
                    backgroundColor: "var(--surface)",
                    borderColor: "var(--border)",
                  }}
                >
                  →
                </button>
              </div>
            </div>

            <div ref={chainsScrollRef} className="flex gap-6 overflow-x-auto pb-2 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
              {topChains.map((rest) => (
                <div key={`chain-${rest.id}`} className="w-72 shrink-0 sm:w-80">
                  <RestaurantCard rest={rest} />
                </div>
              ))}
            </div>
          </section>

          <hr style={{ borderColor: "var(--border)" }} />
        </>
      )}

      {/* Main Delivery Grid + Outlined Filter Pills */}
      <section className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-xl font-extrabold tracking-tight sm:text-2xl">
            {cuisine
              ? `${cuisine} restaurants in ${city}`
              : `Restaurants with online food delivery in ${city}`}
          </h2>
          <span className="tabular text-xs font-medium" style={{ color: "var(--text-muted)" }}>
            {loading ? "Loading..." : `${total} found`}
          </span>
        </div>

        <div className="flex flex-wrap gap-2">
          {(
            [
              { key: "", label: "All Diets" },
              { key: "veg", label: "Pure Veg" },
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
          <select
            aria-label="Filter by minimum rating"
            value={minRating}
            onChange={(e) => setMinRating(e.target.value)}
            className="rounded-full border px-4 py-1.5 text-xs font-semibold transition"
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
          <button
            type="button"
            onClick={() => setUnder600((v) => !v)}
            className="rounded-full border px-4 py-1.5 text-xs font-semibold transition"
            style={{
              backgroundColor: under600 ? "var(--brand-soft)" : "var(--surface)",
              borderColor: under600 ? "var(--brand)" : "var(--border)",
              color: under600 ? "var(--brand)" : "var(--text)",
            }}
          >
            Less than ₹600
          </button>
          <button
            type="button"
            onClick={() => setOpenOnly((v) => !v)}
            className="rounded-full border px-4 py-1.5 text-xs font-semibold transition"
            style={{
              backgroundColor: openOnly ? "var(--brand-soft)" : "var(--surface)",
              borderColor: openOnly ? "var(--brand)" : "var(--border)",
              color: openOnly ? "var(--brand)" : "var(--text)",
            }}
          >
            {openOnly ? "Open Now" : "Include Closed"}
          </button>
          {hasActiveFilters && (
            <button
              type="button"
              onClick={clearAllFilters}
              className="rounded-full px-3.5 py-1.5 text-xs font-bold underline"
              style={{ color: "var(--brand)" }}
            >
              Clear Filters
            </button>
          )}
        </div>

        {error && (
          <div
            className="rounded-xl border p-4 text-sm"
            style={{
              backgroundColor: "var(--danger-soft)",
              borderColor: "var(--danger)",
              color: "var(--danger)",
            }}
          >
            {error}
          </div>
        )}

        {loading ? (
          <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
            {Array.from({ length: 8 }).map((_, i) => (
              <div key={i} className="space-y-2.5">
                <div className="skeleton aspect-[16/10] w-full rounded-2xl" />
                <div className="skeleton h-4 w-3/4 rounded" />
                <div className="skeleton h-3 w-1/2 rounded" />
              </div>
            ))}
          </div>
        ) : restaurants.length === 0 ? (
          <div
            className="space-y-3 rounded-2xl border p-10 text-center"
            style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
          >
            <p className="font-semibold">No matching restaurants found in {city}.</p>
            <p className="text-sm" style={{ color: "var(--text-muted)" }}>
              Try clearing your filters, switching city, or asking Twiggy Genie AI.
            </p>
            {hasActiveFilters && (
              <button
                type="button"
                onClick={clearAllFilters}
                className="rounded-xl px-4 py-2 text-xs font-bold text-white"
                style={{ backgroundColor: "var(--brand)" }}
              >
                Clear Filters
              </button>
            )}
          </div>
        ) : (
          <div className="space-y-6">
            <div className="grid gap-7 sm:grid-cols-2 lg:grid-cols-4">
              {restaurants.map((rest) => (
                <RestaurantCard key={rest.id} rest={rest} />
              ))}
            </div>
            {restaurants.length < total && (
              <div className="flex flex-col items-center gap-2 pt-2">
                <p className="tabular text-xs" style={{ color: "var(--text-muted)" }}>
                  Showing {restaurants.length} of {total} restaurants in {city}
                </p>
                <button
                  type="button"
                  disabled={loadingMore}
                  onClick={() => void fetchRestaurants(restaurants.length, true)}
                  className="rounded-xl border px-6 py-2.5 text-sm font-bold transition hover:opacity-90 disabled:opacity-50"
                  style={{
                    backgroundColor: "var(--surface)",
                    borderColor: "var(--brand)",
                    color: "var(--brand)",
                  }}
                >
                  {loadingMore ? "Loading more..." : "Load More Restaurants"}
                </button>
              </div>
            )}
          </div>
        )}
      </section>
    </div>
  );
}
