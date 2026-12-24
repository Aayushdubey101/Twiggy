"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import {
  apiRequest,
  clearStoredToken,
  getStoredToken,
  getTokenUserId,
} from "@/lib/api-client";
import { clearGenieSession } from "@/lib/genie-session";
import {
  SUPPORTED_CITIES,
  getSelectedCity,
  notifyAuthUpdated,
  notifyCartUpdated,
  setSelectedCity,
} from "@/lib/events";
import type { CartState } from "@/types/restaurant.types";

export function AppHeader() {
  const router = useRouter();
  const pathname = usePathname();
  const [city, setCity] = useState("Prayagraj");
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [cityQuery, setCityQuery] = useState("");
  const [loggedIn, setLoggedIn] = useState(false);
  const [cartCount, setCartCount] = useState(0);
  const [headerQuery, setHeaderQuery] = useState("");

  const syncHeaderState = useCallback(async () => {
    const token = getStoredToken();
    setLoggedIn(Boolean(token));
    if (!token) {
      setCartCount(0);
      return;
    }
    try {
      const cart = await apiRequest<CartState>("/api/v1/cart");
      setCartCount(cart.item_count);
    } catch (err) {
      const message = err instanceof Error ? err.message.toLowerCase() : "";
      if (message.includes("expired") || message.includes("unauthorized") || message.includes("401")) {
        clearStoredToken();
        setLoggedIn(false);
      }
      setCartCount(0);
    }
  }, []);

  useEffect(() => {
    setCity(getSelectedCity());
    void syncHeaderState();

    const onCart = () => void syncHeaderState();
    const onAuth = () => void syncHeaderState();
    const onCity = () => setCity(getSelectedCity());

    window.addEventListener("twiggy:cart-updated", onCart);
    window.addEventListener("twiggy:auth-updated", onAuth);
    window.addEventListener("twiggy:city-updated", onCity);
    return () => {
      window.removeEventListener("twiggy:cart-updated", onCart);
      window.removeEventListener("twiggy:auth-updated", onAuth);
      window.removeEventListener("twiggy:city-updated", onCity);
    };
  }, [syncHeaderState]);

  const filteredCities = useMemo(() => {
    const q = cityQuery.trim().toLowerCase();
    if (!q) {
      return [...SUPPORTED_CITIES];
    }
    return SUPPORTED_CITIES.filter((c) => c.toLowerCase().includes(q));
  }, [cityQuery]);

  async function chooseCity(nextCity: string) {
    setCity(nextCity);
    setDrawerOpen(false);
    setCityQuery("");
    if (getStoredToken()) {
      try {
        await apiRequest("/api/v1/profile", {
          method: "PATCH",
          body: JSON.stringify({ city: nextCity }),
        });
      } catch {
        // Still switch local browsing city even if profile sync fails offline.
      }
    }
    setSelectedCity(nextCity);
  }

  function handleSignOut() {
    const prevUserId = getTokenUserId();
    clearGenieSession("header-signout", prevUserId);
    clearStoredToken();
    setLoggedIn(false);
    setCartCount(0);
    notifyAuthUpdated();
    notifyCartUpdated();
    router.push("/login");
  }

  function handleHeaderSearch(e: FormEvent) {
    e.preventDefault();
    const q = headerQuery.trim();
    if (q) {
      router.push(`/search?q=${encodeURIComponent(q)}`);
    } else {
      router.push("/search");
    }
  }

  return (
    <>
      <header
        className="sticky top-0 z-30 border-b shadow-[0_2px_12px_rgba(0,0,0,0.05)]"
        style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
      >
        <div className="mx-auto flex max-w-[1400px] flex-wrap items-center justify-between gap-x-3 gap-y-2 px-3 py-2.5 sm:px-6 md:h-20 md:flex-nowrap md:py-0 lg:px-8">
          <div className="flex shrink-0 items-center gap-3 sm:gap-4">
            <Link href="/" className="flex items-center gap-2 font-bold tracking-tight">
              <span
                className="inline-flex h-9 w-9 items-center justify-center rounded-xl text-base font-extrabold text-white shadow-sm"
                style={{ backgroundColor: "var(--brand)" }}
              >
                T
              </span>
              <span className="hidden text-lg sm:inline">Twiggy</span>
            </Link>

            <button
              type="button"
              onClick={() => setDrawerOpen(true)}
              className="flex items-center gap-1.5 text-left text-xs font-semibold transition hover:opacity-80 sm:text-sm"
            >
              <span className="border-b-2 border-current pb-0.5">{city}</span>
              <span className="text-[11px]" style={{ color: "var(--brand)" }}>
                ▾
              </span>
            </button>
          </div>

          {/* Interactive Header Search Bar -> navigates cleanly to /search?q=... */}
          {pathname !== "/search" && (
            <form
              onSubmit={handleHeaderSearch}
              className="order-last flex w-full items-center gap-2 rounded-xl border px-3 py-1.5 md:order-none md:w-auto md:max-w-md md:flex-1"
              style={{
                backgroundColor: "var(--surface-muted)",
                borderColor: "var(--border)",
              }}
            >
              <input
                type="text"
                value={headerQuery}
                onChange={(e) => setHeaderQuery(e.target.value)}
                placeholder={`Search restaurants & food in ${city}...`}
                aria-label={`Search restaurants and food in ${city}`}
                className="min-w-0 flex-1 bg-transparent text-xs outline-none md:text-sm"
                style={{ color: "var(--text)" }}
              />
              <button
                type="submit"
                className="shrink-0 rounded-lg px-2.5 py-1 text-xs font-bold transition hover:opacity-85"
                style={{ color: "var(--brand)" }}
              >
                Search
              </button>
            </form>
          )}

          <nav className="flex items-center gap-3 text-xs font-semibold sm:gap-5 sm:text-sm">
            <Link href="/orders" className="whitespace-nowrap transition hover:opacity-75">
              Orders
            </Link>
            <Link href="/profile" className="whitespace-nowrap transition hover:opacity-75">
              Profile
            </Link>
            <Link
              href="/cart"
              className="flex items-center gap-1.5 whitespace-nowrap transition hover:opacity-75"
            >
              <span
                className="tabular inline-flex h-5 min-w-[1.25rem] items-center justify-center rounded px-1.5 text-xs font-bold text-white"
                style={{ backgroundColor: cartCount > 0 ? "var(--brand)" : "#71717a" }}
              >
                {cartCount}
              </span>
              <span>Cart</span>
            </Link>

            {loggedIn ? (
              <button
                type="button"
                onClick={handleSignOut}
                className="whitespace-nowrap rounded-lg border px-3 py-1.5 text-xs font-semibold transition hover:opacity-85 sm:text-sm"
                style={{ borderColor: "var(--border)" }}
              >
                Sign out
              </button>
            ) : (
              <Link
                href="/login"
                className="whitespace-nowrap rounded-lg px-3.5 py-1.5 text-xs font-semibold text-white transition hover:opacity-90 sm:text-sm"
                style={{ backgroundColor: "var(--brand)" }}
              >
                Sign In
              </Link>
            )}
          </nav>
        </div>
      </header>

      {/* Left Location Slide-Over Drawer */}
      {drawerOpen && (
        <div className="fixed inset-0 z-50 flex">
          <div
            className="fixed inset-0 bg-black/45"
            onClick={() => setDrawerOpen(false)}
            aria-hidden="true"
          />
          <aside
            aria-label="Choose delivery city"
            className="relative z-10 flex h-full w-full max-w-sm flex-col gap-5 p-6 shadow-2xl"
            style={{ backgroundColor: "var(--surface)" }}
          >
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-bold">Select delivery city</h2>
              <button
                type="button"
                onClick={() => setDrawerOpen(false)}
                className="rounded-lg px-2.5 py-1 text-lg font-bold hover:opacity-70"
                aria-label="Close location drawer"
              >
                ×
              </button>
            </div>

            <input
              type="text"
              value={cityQuery}
              onChange={(e) => setCityQuery(e.target.value)}
              placeholder="Search for city (e.g. Prayagraj, Lucknow)"
              className="w-full rounded-xl border px-4 py-3 text-sm"
              style={{
                backgroundColor: "var(--surface-muted)",
                borderColor: "var(--border)",
              }}
              autoFocus
            />

            <div className="flex-1 space-y-1.5 overflow-y-auto">
              {filteredCities.map((c) => {
                const active = c === city;
                return (
                  <button
                    key={c}
                    type="button"
                    onClick={() => chooseCity(c)}
                    className="flex w-full items-center justify-between rounded-xl border px-4 py-3 text-left text-sm font-medium transition hover:opacity-90"
                    style={{
                      backgroundColor: active ? "var(--brand-soft)" : "var(--surface)",
                      borderColor: active ? "var(--brand)" : "var(--border)",
                      color: active ? "var(--brand)" : "var(--text)",
                    }}
                  >
                    <span>📍 {c}</span>
                    {active && <span className="text-xs font-bold">Selected</span>}
                  </button>
                );
              })}
            </div>
          </aside>
        </div>
      )}
    </>
  );
}
