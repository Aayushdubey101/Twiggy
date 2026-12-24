import Link from "next/link";

const FEATURES = [
  {
    title: "Twiggy Genie AI Assistant",
    desc: "Chat naturally in English, Hindi, or Hinglish to discover restaurants, compare cafes, match cravings, add dishes, and track orders.",
  },
  {
    title: "Diet, Jain & Allergen Safety",
    desc: "Your dietary preference, allergens, city, and budget are enforced automatically so unsafe dishes are filtered out before checkout.",
  },
  {
    title: "Verified Grounded Pricing",
    desc: "Every displayed dish price and rating is checked against live menu data. If prices change before ordering, checkout pauses and asks for re-confirmation.",
  },
  {
    title: "Real-Time Order Tracking",
    desc: "Follow orders live through Placed, Accepted, Preparing, Out for Delivery, and Delivered stages with interactive delivery map tracking.",
  },
  {
    title: "Flexible Delivery Addresses",
    desc: "Your saved profile address is pre-filled by default, with an option to deliver to another address or city when ordering for family or friends.",
  },
  {
    title: "Multi-City Discovery",
    desc: "Explore top-rated, famous, budget-friendly, and nearby restaurants across Prayagraj, Lucknow, Kanpur, Varanasi, Jaipur, Indore, Bengaluru, and Delhi.",
  },
];

export default function AboutPage() {
  return (
    <div className="mx-auto max-w-4xl space-y-8 py-4">
      <section
        className="rounded-3xl border p-8 shadow-sm"
        style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
      >
        <span
          className="inline-block rounded-full px-3 py-1 text-xs font-bold"
          style={{ backgroundColor: "var(--brand-soft)", color: "var(--brand)" }}
        >
          About Twiggy
        </span>
        <h1 className="mt-3 text-3xl font-extrabold tracking-tight">
          Built for faster, safer food ordering with AI.
        </h1>
        <p className="mt-3 text-sm leading-relaxed" style={{ color: "var(--text-muted)" }}>
          Twiggy is a modern Indian food ordering platform featuring <strong>Twiggy Genie</strong>,
          an AI copilot designed to remove endless scrolling while keeping strict price, allergen,
          and order-safety guarantees.
        </p>
        <div
          className="mt-5 rounded-2xl border p-4 text-sm"
          style={{ borderColor: "var(--border)", backgroundColor: "var(--bg)" }}
        >
          <p className="font-bold">Developed by Aayush Dubey</p>
          <p className="mt-1 text-xs leading-relaxed" style={{ color: "var(--text-muted)" }}>
            Designed and engineered end-to-end with a modular FastAPI + PostgreSQL + Redis + Kafka +
            Typesense backend, Pydantic AI &amp; MCP tool layer, and a Next.js + React + Tailwind
            frontend.
          </p>
        </div>
      </section>

      <section className="grid gap-4 sm:grid-cols-2">
        {FEATURES.map((f) => (
          <div
            key={f.title}
            className="rounded-2xl border p-5"
            style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
          >
            <h2 className="text-sm font-bold">{f.title}</h2>
            <p className="mt-1.5 text-xs leading-relaxed" style={{ color: "var(--text-muted)" }}>
              {f.desc}
            </p>
          </div>
        ))}
      </section>

      <div className="flex flex-wrap gap-3">
        <Link
          href="/genie"
          className="rounded-xl px-5 py-2.5 text-sm font-semibold text-white"
          style={{ backgroundColor: "var(--brand)" }}
        >
          Try Twiggy Genie
        </Link>
        <Link
          href="/"
          className="rounded-xl border px-5 py-2.5 text-sm font-semibold"
          style={{ borderColor: "var(--border)", backgroundColor: "var(--surface)" }}
        >
          Browse Restaurants
        </Link>
      </div>
    </div>
  );
}
