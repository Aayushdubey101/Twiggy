import Link from "next/link";

const SECTIONS = [
  {
    heading: "1. Acceptance of Terms",
    body: "By accessing or using Twiggy, you agree to these Terms and Conditions. Twiggy connects customers with participating restaurants and provides an AI-assisted ordering experience.",
  },
  {
    heading: "2. Orders & Pricing Accuracy",
    body: "Menu prices, taxes, and delivery fees are verified live before order confirmation. If a restaurant changes prices or closes between preview and placement, your order will not be charged and you will be prompted to review the updated preview.",
  },
  {
    heading: "3. User Confirmation & Account Safety",
    body: "No order is placed or cancelled without explicit user confirmation. You are responsible for keeping your login credentials secure and providing accurate delivery details.",
  },
  {
    heading: "4. AI Copilot Disclaimer",
    body: "Twiggy Genie provides recommendations grounded in live catalog data and your saved dietary/allergen preferences. Always verify critical allergy notes directly with the restaurant if you have severe medical allergies.",
  },
];

export default function TermsPage() {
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
          <h1 className="text-2xl font-extrabold">Terms &amp; Conditions</h1>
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
