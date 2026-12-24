"use client";

import Link from "next/link";
import { FormEvent, useEffect, useMemo, useState } from "react";
import { apiRequest, getStoredToken } from "@/lib/api-client";
import {
  buildOsmEmbedUrl,
  geocodeOptionalAddress,
  getCityGeoPoint,
  type GeoPoint,
} from "@/lib/city-coords";
import { SUPPORTED_CITIES, setSelectedCity } from "@/lib/events";

interface ProfileData {
  email: string;
  full_name: string;
  diet: string;
  allergens: string[];
  city: string;
  address: string | null;
  budget_paise: number;
  favourite_dishes?: string[];
  usual_restaurants?: string[];
  preferred_spice_level?: number | null;
}

const COMMON_ALLERGENS = [
  { key: "peanut", label: "Peanut" },
  { key: "dairy", label: "Dairy" },
  { key: "gluten", label: "Gluten" },
  { key: "soy", label: "Soy" },
  { key: "egg", label: "Egg" },
  { key: "tree_nut", label: "Tree Nut" },
];

function normalizeAllergenToken(raw: string): string {
  return raw.trim().toLowerCase().replaceAll(" ", "_");
}

export default function ProfilePage() {
  const [profile, setProfile] = useState<ProfileData | null>(null);
  const [allergensInput, setAllergensInput] = useState("");
  const [budgetRupees, setBudgetRupees] = useState("500");
  const [mapPoint, setMapPoint] = useState<GeoPoint>(() => getCityGeoPoint("Prayagraj"));
  const [pinBusy, setPinBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!getStoredToken()) {
      setError("Please sign in to manage your profile.");
      setLoading(false);
      return;
    }
    void (async () => {
      try {
        const data = await apiRequest<ProfileData>("/api/v1/profile");
        setProfile(data);
        setAllergensInput(data.allergens.join(", "));
        setBudgetRupees(String(Math.round(data.budget_paise / 100)));
        setMapPoint(getCityGeoPoint(data.city));
      } catch (err) {
        setError(err instanceof Error ? err.message : "Sign in to view your profile.");
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  const parsedAllergens = useMemo(
    () =>
      allergensInput
        .split(",")
        .map((p) => normalizeAllergenToken(p))
        .filter(Boolean),
    [allergensInput],
  );

  function toggleAllergen(tag: string) {
    const normalized = normalizeAllergenToken(tag);
    const exists = parsedAllergens.includes(normalized);
    const next = exists
      ? parsedAllergens.filter((a) => a !== normalized)
      : [...parsedAllergens, normalized];
    setAllergensInput(next.join(", "));
  }

  async function handlePinExactAddress() {
    if (!profile?.address?.trim()) {
      setMapPoint(getCityGeoPoint(profile?.city || "Prayagraj"));
      return;
    }
    setPinBusy(true);
    const resolved = await geocodeOptionalAddress(profile.address, profile.city);
    setMapPoint(resolved ?? getCityGeoPoint(profile.city));
    setPinBusy(false);
  }

  async function handleSave(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!profile) return;
    setError("");
    setMessage("");
    const trimmedName = profile.full_name.trim();
    if (!trimmedName) {
      setError("Full name is required.");
      return;
    }
    const numericBudget = Number(budgetRupees || "0");
    if (!Number.isFinite(numericBudget) || numericBudget < 0) {
      setError("Default budget must be a non-negative amount (₹0 or more).");
      return;
    }
    try {
      const updated = await apiRequest<ProfileData>("/api/v1/profile", {
        method: "PATCH",
        body: JSON.stringify({
          full_name: trimmedName,
          diet: profile.diet,
          city: profile.city,
          address: profile.address?.trim() || "",
          allergens: parsedAllergens,
          budget_paise: Math.round(numericBudget * 100),
        }),
      });
      setProfile(updated);
      setAllergensInput(updated.allergens.join(", "));
      setSelectedCity(updated.city);
      setMapPoint(getCityGeoPoint(updated.city));
      setMessage("Profile & dietary preferences saved.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save profile.");
    }
  }

  if (loading) {
    return (
      <div className="mx-auto max-w-5xl grid gap-6 lg:grid-cols-12">
        <div className="skeleton h-96 rounded-2xl lg:col-span-7" />
        <div className="skeleton h-96 rounded-2xl lg:col-span-5" />
      </div>
    );
  }

  if (!profile) {
    return (
      <div
        className="mx-auto max-w-lg rounded-2xl border p-8 text-center space-y-4"
        style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
      >
        <h1 className="text-xl font-bold">Profile &amp; Dietary Preferences</h1>
        <p className="text-sm" style={{ color: "var(--danger)" }}>
          {error || "Please sign in to manage your profile."}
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

  const hasStreetAddress = Boolean(profile.address && profile.address.trim().length > 0);

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight">Profile &amp; Preferences</h1>
          <p className="text-sm" style={{ color: "var(--text-muted)" }}>
            Your diet, allergen, budget, and city settings personalize search, checkout, and Twiggy Genie safety checks.
          </p>
        </div>
        <div
          className="rounded-xl border px-4 py-2 text-xs font-semibold"
          style={{ backgroundColor: "var(--brand-soft)", borderColor: "var(--brand)", color: "var(--brand)" }}
        >
          {profile.diet.toUpperCase()} · ₹{Math.max(0, Number(budgetRupees) || 0)} budget · {profile.city}
        </div>
      </div>

      {error && (
        <div
          className="rounded-xl px-4 py-3 text-sm"
          style={{ backgroundColor: "var(--danger-soft)", color: "var(--danger)" }}
        >
          {error}
        </div>
      )}
      {message && (
        <div
          className="rounded-xl px-4 py-3 text-sm font-medium"
          style={{ backgroundColor: "var(--brand-soft)", color: "var(--brand)" }}
        >
          {message}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-12">
        {/* Left Card: Account & Guardrails Form */}
        <form
          onSubmit={handleSave}
          className="space-y-5 rounded-2xl border p-6 shadow-sm lg:col-span-7"
          style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
        >
          <div className="flex items-center justify-between border-b pb-3" style={{ borderColor: "var(--border)" }}>
            <h2 className="text-base font-bold">Account &amp; Safety Guardrails</h2>
            <span className="text-xs" style={{ color: "var(--text-muted)" }}>
              {profile.email}
            </span>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="profile-name" className="mb-1 block text-xs font-semibold uppercase tracking-wide">
                Full Name
              </label>
              <input
                id="profile-name"
                type="text"
                required
                value={profile.full_name}
                onChange={(e) => setProfile({ ...profile, full_name: e.target.value })}
                className="w-full rounded-xl border px-3.5 py-2.5 text-sm"
                style={{ borderColor: "var(--border)", backgroundColor: "var(--bg)" }}
              />
            </div>

            <div>
              <label htmlFor="profile-city" className="mb-1 block text-xs font-semibold uppercase tracking-wide">
                City
              </label>
              <select
                id="profile-city"
                value={profile.city}
                onChange={(e) => {
                  const nextCity = e.target.value;
                  setProfile({ ...profile, city: nextCity });
                  setMapPoint(getCityGeoPoint(nextCity));
                }}
                className="w-full rounded-xl border px-3.5 py-2.5 text-sm"
                style={{ borderColor: "var(--border)", backgroundColor: "var(--bg)" }}
              >
                {SUPPORTED_CITIES.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="profile-diet" className="mb-1 block text-xs font-semibold uppercase tracking-wide">
                Dietary Preference
              </label>
              <select
                id="profile-diet"
                value={profile.diet}
                onChange={(e) => setProfile({ ...profile, diet: e.target.value })}
                className="w-full rounded-xl border px-3.5 py-2.5 text-sm"
                style={{ borderColor: "var(--border)", backgroundColor: "var(--bg)" }}
              >
                <option value="veg">Veg</option>
                <option value="jain">Jain</option>
                <option value="eggetarian">Eggetarian</option>
                <option value="nonveg">Non-Veg</option>
              </select>
            </div>

            <div>
              <label htmlFor="profile-budget" className="mb-1 block text-xs font-semibold uppercase tracking-wide">
                Default Budget (₹)
              </label>
              <input
                id="profile-budget"
                type="number"
                min={0}
                value={budgetRupees}
                onChange={(e) => setBudgetRupees(e.target.value)}
                className="tabular w-full rounded-xl border px-3.5 py-2.5 text-sm"
                style={{ borderColor: "var(--border)", backgroundColor: "var(--bg)" }}
              />
            </div>
          </div>

          <div className="space-y-2">
            <label htmlFor="profile-allergens" className="block text-xs font-semibold uppercase tracking-wide">
              Allergen Restrictions
            </label>
            <div className="flex flex-wrap gap-1.5">
              {COMMON_ALLERGENS.map((item) => {
                const active = parsedAllergens.includes(item.key);
                return (
                  <button
                    key={item.key}
                    type="button"
                    onClick={() => toggleAllergen(item.key)}
                    className="rounded-full border px-3 py-1 text-xs font-semibold transition"
                    style={{
                      backgroundColor: active ? "var(--danger-soft)" : "var(--surface-muted)",
                      borderColor: active ? "var(--danger)" : "var(--border)",
                      color: active ? "var(--danger)" : "var(--text)",
                    }}
                  >
                    {active ? `✕ ${item.label}` : `+ ${item.label}`}
                  </button>
                );
              })}
            </div>
            <input
              id="profile-allergens"
              type="text"
              placeholder="Comma-separated (e.g. peanut, dairy)"
              value={allergensInput}
              onChange={(e) => setAllergensInput(e.target.value)}
              className="w-full rounded-xl border px-3.5 py-2 text-sm"
              style={{ borderColor: "var(--border)", backgroundColor: "var(--bg)" }}
            />
          </div>

          <div>
            <label htmlFor="profile-address" className="mb-1 block text-xs font-semibold uppercase tracking-wide">
              Delivery Address (Optional)
            </label>
            <input
              id="profile-address"
              type="text"
              placeholder="Leave blank for city-level only, or add street/locality"
              value={profile.address ?? ""}
              onChange={(e) => setProfile({ ...profile, address: e.target.value })}
              className="w-full rounded-xl border px-3.5 py-2.5 text-sm"
              style={{ borderColor: "var(--border)", backgroundColor: "var(--bg)" }}
            />
          </div>

          <button
            type="submit"
            className="w-full rounded-xl px-4 py-3 text-sm font-bold text-white transition hover:opacity-95"
            style={{ backgroundColor: "var(--brand)" }}
          >
            Save Preferences
          </button>
        </form>

        {/* Right Card: Instant 0ms City Map Pin (+ Optional Exact Address Pin) */}
        <section
          className="flex flex-col justify-between gap-4 rounded-2xl border p-6 shadow-sm lg:col-span-5"
          style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
        >
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-bold">Delivery Location Pin</h2>
              <span
                className="rounded-full px-2.5 py-0.5 text-[11px] font-semibold"
                style={{ backgroundColor: "var(--brand-soft)", color: "var(--brand)" }}
              >
                {mapPoint.precision === "address" ? "Address Pin" : "City Pin"}
              </span>
            </div>

            <div
              className="rounded-xl border p-3 text-xs"
              style={{ backgroundColor: "var(--surface-muted)", borderColor: "var(--border)" }}
            >
              <div className="font-bold">📍 {profile.city}</div>
              {hasStreetAddress ? (
                <div className="mt-1" style={{ color: "var(--text-muted)" }}>
                  {profile.address}
                </div>
              ) : (
                <div className="mt-1" style={{ color: "var(--text-muted)" }}>
                  City-level pin active (no street or apartment address stored).
                </div>
              )}
            </div>

            <div className="relative isolate overflow-hidden rounded-xl border" style={{ borderColor: "var(--border)" }}>
              <iframe
                title={`Map pin for ${mapPoint.label}`}
                src={buildOsmEmbedUrl(mapPoint)}
                className="block h-64 w-full border-0"
                loading="lazy"
              />
            </div>
            <a
              href={`https://www.openstreetmap.org/?mlat=${mapPoint.lat}&mlon=${mapPoint.lng}#map=14/${mapPoint.lat}/${mapPoint.lng}`}
              target="_blank"
              rel="noreferrer"
              className="inline-block text-[11px] font-semibold underline"
              style={{ color: "var(--brand)" }}
            >
              Open map pin in OpenStreetMap ↗
            </a>
          </div>

          {hasStreetAddress && (
            <button
              type="button"
              disabled={pinBusy}
              onClick={() => void handlePinExactAddress()}
              className="w-full rounded-xl border px-4 py-2.5 text-xs font-bold transition hover:opacity-85 disabled:opacity-50"
              style={{ borderColor: "var(--brand)", color: "var(--brand)" }}
            >
              {pinBusy ? "Locating address..." : "Pin Entered Address on Map"}
            </button>
          )}
        </section>
      </div>

      {/* Learned Preferences Memory */}
      <section
        className="space-y-3 rounded-2xl border p-6 shadow-sm"
        style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-bold">Learned Preferences (Genie Memory)</h2>
            <p className="text-xs" style={{ color: "var(--text-muted)" }}>
              Automatically learned from your orders so Twiggy Genie personalizes suggestions.
            </p>
          </div>
          <button
            type="button"
            onClick={() => {
              if (!window.confirm("Clear all learned dishes and usual restaurants from Genie memory?")) {
                return;
              }
              void (async () => {
                setError("");
                setMessage("");
                try {
                  const updated = await apiRequest<ProfileData>("/api/v1/profile", {
                    method: "PATCH",
                    body: JSON.stringify({ favourite_dishes: [], usual_restaurants: [] }),
                  });
                  setProfile(updated);
                  setMessage("Learned preferences cleared.");
                } catch (err) {
                  setError(err instanceof Error ? err.message : "Could not clear preferences.");
                }
              })();
            }}
            className="rounded-lg border px-3 py-1.5 text-xs font-semibold hover:opacity-80"
            style={{ borderColor: "var(--border)", color: "var(--danger)" }}
          >
            Clear Learned Memory
          </button>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div
            className="rounded-xl border p-3.5 text-xs"
            style={{ backgroundColor: "var(--surface-muted)", borderColor: "var(--border)" }}
          >
            <div className="mb-2 font-bold uppercase tracking-wide" style={{ color: "var(--text-muted)" }}>
              Favourite Dishes
            </div>
            {(profile.favourite_dishes ?? []).length > 0 ? (
              <div className="flex flex-wrap gap-1.5">
                {(profile.favourite_dishes ?? []).map((dish) => (
                  <Link
                    key={dish}
                    href={`/search?q=${encodeURIComponent(dish)}&tab=dishes`}
                    className="rounded-full px-2.5 py-1 font-medium transition hover:opacity-80"
                    style={{ backgroundColor: "var(--brand-soft)", color: "var(--brand)" }}
                  >
                    {dish}
                  </Link>
                ))}
              </div>
            ) : (
              <span style={{ color: "var(--text-muted)" }}>No dishes learned yet.</span>
            )}
          </div>

          <div
            className="rounded-xl border p-3.5 text-xs"
            style={{ backgroundColor: "var(--surface-muted)", borderColor: "var(--border)" }}
          >
            <div className="mb-2 font-bold uppercase tracking-wide" style={{ color: "var(--text-muted)" }}>
              Usual Restaurants
            </div>
            {(profile.usual_restaurants ?? []).length > 0 ? (
              <div className="flex flex-wrap gap-1.5">
                {(profile.usual_restaurants ?? []).map((rest) => (
                  <Link
                    key={rest}
                    href={`/search?q=${encodeURIComponent(rest)}&tab=restaurants`}
                    className="rounded-full px-2.5 py-1 font-medium transition hover:opacity-80"
                    style={{ backgroundColor: "var(--amber-soft)", color: "#78350f" }}
                  >
                    {rest}
                  </Link>
                ))}
              </div>
            ) : (
              <span style={{ color: "var(--text-muted)" }}>No restaurants learned yet.</span>
            )}
          </div>
        </div>
      </section>
    </div>
  );
}
