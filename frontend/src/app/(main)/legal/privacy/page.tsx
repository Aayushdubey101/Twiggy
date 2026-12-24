import Link from "next/link";

const SECTIONS = [
  {
    heading: "1. Information We Collect",
    body: "We store the profile details you provide (name, email, city, delivery address, diet, allergens, and budget) along with cart, order history, and chat messages needed to deliver personalized service.",
  },
  {
    heading: "2. How We Use Your Data",
    body: "Your data is used to personalize restaurant search, enforce dietary and allergen safety filters, process orders, and show live delivery status. We do not sell personal data to third parties.",
  },
  {
    heading: "3. Security & Masking",
    body: "Passwords are hashed securely, authentication uses signed tokens, and sensitive fields such as phone numbers, tokens, and addresses are masked in operational trace logs.",
  },
  {
    heading: "4. Your Controls",
    body: "You can update your city, address, allergens, and budget anytime from the Profile page, and clear learned Genie preferences with one click.",
  },
];

export default function PrivacyPage() {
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
          <h1 className="text-2xl font-extrabold">Privacy Policy</h1>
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
