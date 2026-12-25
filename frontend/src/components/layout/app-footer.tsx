"use client";

import Link from "next/link";
import { SUPPORTED_CITIES, setSelectedCity } from "@/lib/events";
import { apiRequest, getStoredToken } from "@/lib/api-client";

export function AppFooter() {
  async function handleCityClick(city: string) {
    setSelectedCity(city);
    if (getStoredToken()) {
      await apiRequest("/api/v1/profile", {
        method: "PATCH",
        body: JSON.stringify({ city }),
      }).catch(() => {});
    }
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  return (
    <footer
      className="mt-12 border-t"
      style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
    >
      <div className="mx-auto max-w-[1400px] px-4 pb-24 pt-10 sm:px-6 lg:px-8">
        <div className="grid gap-8 sm:grid-cols-2 lg:grid-cols-4">
          <div className="space-y-3">
            <Link href="/" className="inline-flex items-center gap-2 font-bold tracking-tight">
              <span
                className="inline-flex h-8 w-8 items-center justify-center rounded-xl text-sm font-extrabold text-white"
                style={{ backgroundColor: "var(--brand)" }}
              >
                T
              </span>
              <span className="text-lg">Twiggy</span>
            </Link>
            <p className="text-xs leading-relaxed" style={{ color: "var(--text-muted)" }}>
              Smart food discovery and ordering powered by Twiggy Genie AI, with real-time order
              tracking and dietary safety built in.
            </p>
          </div>

          <div className="space-y-2.5">
            <h3 className="text-xs font-bold uppercase tracking-wider">Company</h3>
            <ul className="space-y-2 text-xs" style={{ color: "var(--text-muted)" }}>
              <li>
                <Link href="/about" className="transition hover:text-[var(--brand)]">
                  About Twiggy
                </Link>
              </li>
              <li>
                <Link href="/genie" className="transition hover:text-[var(--brand)]">
                  Twiggy Genie AI
                </Link>
              </li>
              <li>
                <Link href="/orders" className="transition hover:text-[var(--brand)]">
                  Track Orders
                </Link>
              </li>
              <li>
                <Link href="/profile" className="transition hover:text-[var(--brand)]">
                  Preferences &amp; Guardrails
                </Link>
              </li>
            </ul>
          </div>

          <div className="space-y-2.5">
            <h3 className="text-xs font-bold uppercase tracking-wider">Legal &amp; Policies</h3>
            <ul className="space-y-2 text-xs" style={{ color: "var(--text-muted)" }}>
              <li>
                <Link href="/legal/terms" className="transition hover:text-[var(--brand)]">
                  Terms &amp; Conditions
                </Link>
              </li>
              <li>
                <Link href="/legal/privacy" className="transition hover:text-[var(--brand)]">
                  Privacy Policy
                </Link>
              </li>
              <li>
                <Link href="/legal/cookies" className="transition hover:text-[var(--brand)]">
                  Cookie Policy
                </Link>
              </li>
              <li>
                <Link href="/legal/refund" className="transition hover:text-[var(--brand)]">
                  Refund &amp; Cancellation Policy
                </Link>
              </li>
            </ul>
          </div>

          <div className="space-y-2.5">
            <h3 className="text-xs font-bold uppercase tracking-wider">We Deliver In</h3>
            <div className="flex flex-wrap gap-1.5">
              {SUPPORTED_CITIES.map((city) => (
                <button
                  key={city}
                  type="button"
                  onClick={() => void handleCityClick(city)}
                  className="rounded-full border px-2.5 py-1 text-[11px] font-medium transition hover:border-[var(--brand)] hover:text-[var(--brand)]"
                  style={{ borderColor: "var(--border)", color: "var(--text-muted)" }}
                >
                  {city}
                </button>
              ))}
            </div>
          </div>
        </div>

        <div
          className="mt-8 flex flex-wrap items-center justify-between gap-2 border-t pt-5 text-[11px]"
          style={{ borderColor: "var(--border)", color: "var(--text-muted)" }}
        >
          <span>© {new Date().getFullYear()} Twiggy. All rights reserved.</span>
          <span className="font-semibold" style={{ color: "var(--text)" }}>
            Developed by Aayush Dubey
          </span>
        </div>
      </div>
    </footer>
  );
}
