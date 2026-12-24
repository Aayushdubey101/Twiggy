import Link from "next/link";

const SECTIONS = [
  {
    heading: "1. What Are Cookies & Local Storage?",
    body: "Twiggy uses browser cookies and local storage to remember your active session, selected delivery city, and cart state so the app loads quickly across page refreshes.",
  },
  {
    heading: "2. Essential Cookies Only",
    body: "We rely on essential functional storage for authentication, city preference, and keeping your Twiggy Genie conversation smoothly connected.",
  },
  {
    heading: "3. Managing Your Preferences",
    body: "You can clear site cookies or local storage at any time from your browser settings. Signing out immediately removes your active authentication token.",
  },
];

export default function CookiesPage() {
  return (
    <div className="mx-auto max-w-3xl space-y-6 py-4">
      <Link href="/" className="text-xs font-semibold" style={{ color: "var(--brand)" }}>
        ← Back to Home
      </Link>
      <div
        className="space-y-6 rounded-3xl border p-8"
        style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
      >
        <div>
          <h1 className="text-2xl font-extrabold">Cookie Policy</h1>
          <p className="mt-1 text-xs" style={{ color: "var(--text-muted)" }}>
            Last updated: December 2026 · Twiggy (Developed by Aayush Dubey)
          </p>
        </div>
        {SECTIONS.map((s) => (
          <section key={s.heading} className="space-y-1.5">
            <h2 className="text-sm font-bold">{s.heading}</h2>
            <p className="text-xs leading-relaxed" style={{ color: "var(--text-muted)" }}>
              {s.body}
            </p>
          </section>
        ))}
      </div>
    </div>
  );
}
