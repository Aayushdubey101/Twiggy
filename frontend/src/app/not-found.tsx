import Link from "next/link";

export default function NotFoundPage() {
  return (
    <div
      className="mx-auto max-w-md rounded-2xl border p-8 text-center space-y-4 my-12"
      style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
    >
      <h2 className="text-2xl font-bold">Page not found</h2>
      <p className="text-sm" style={{ color: "var(--text-muted)" }}>
        The page you requested does not exist.
      </p>
      <Link
        href="/"
        className="inline-block rounded-xl px-4 py-2 text-sm font-semibold text-white"
        style={{ backgroundColor: "var(--brand)" }}
      >
        Back home
      </Link>
    </div>
  );
}
