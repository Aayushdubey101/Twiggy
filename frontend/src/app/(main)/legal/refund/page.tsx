import Link from "next/link";

const SECTIONS = [
  {
    heading: "1. Order Cancellation",
    body: "Orders may be cancelled before the restaurant begins preparation. Every cancellation requires explicit confirmation to prevent accidental taps.",
  },
  {
    heading: "2. Price Changes & Unavailable Items",
    body: "If a restaurant closes or changes prices between order preview and confirmation, the order is automatically blocked and zero amount is charged.",
  },
  {
    heading: "3. Refund Eligibility & Timelines",
    body: "Eligible cancellations and failed deliveries are refunded to the original payment method. Demo/simulated payments on this environment reflect refund status immediately in order history.",
  },
  {
    heading: "4. Need Help?",
    body: "Open the Orders page to view live status, cancellation reason, and timeline updates for any order placed on your account.",
  },
];

export default function RefundPage() {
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
          <h1 className="text-2xl font-extrabold">Refund &amp; Cancellation Policy</h1>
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
