"use client";

export default function ErrorPage({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <div
      className="mx-auto max-w-md rounded-2xl border p-8 text-center space-y-4 my-12"
      style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
    >
      <h2 className="text-xl font-bold">Something went wrong</h2>
      <p className="text-sm" style={{ color: "var(--text-muted)" }}>
        {error.message || "An unexpected error occurred."}
      </p>
      <button
        type="button"
        onClick={reset}
        className="rounded-xl px-4 py-2 text-sm font-semibold text-white"
        style={{ backgroundColor: "var(--brand)" }}
      >
        Try again
      </button>
    </div>
  );
}
