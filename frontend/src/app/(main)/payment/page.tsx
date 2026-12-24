"use client";

import Link from "next/link";
import { Suspense, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";
import { apiRequest, formatINR } from "@/lib/api-client";
import { notifyCartUpdated } from "@/lib/events";

function buildQrMatrix(seed: string, size = 21): boolean[][] {
  let h = 2166136261;
  for (let i = 0; i < seed.length; i++) {
    h ^= seed.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  const grid: boolean[][] = Array.from({ length: size }, () => Array(size).fill(false));
  const paintFinder = (r0: number, c0: number) => {
    for (let r = 0; r < 7; r++) {
      for (let c = 0; c < 7; c++) {
        const border = r === 0 || r === 6 || c === 0 || c === 6;
        const inner = r >= 2 && r <= 4 && c >= 2 && c <= 4;
        grid[r0 + r][c0 + c] = border || inner;
      }
    }
  };
  paintFinder(0, 0);
  paintFinder(0, size - 7);
  paintFinder(size - 7, 0);

  for (let r = 0; r < size; r++) {
    for (let c = 0; c < size; c++) {
      const inFinder =
        (r < 8 && c < 8) || (r < 8 && c >= size - 8) || (r >= size - 8 && c < 8);
      if (inFinder) continue;
      h ^= (r * 31 + c * 17) & 0xff;
      h = Math.imul(h, 16777619);
      grid[r][c] = (h >>> 0) % 3 !== 0;
    }
  }
  return grid;
}

function PaymentContent() {
  const sp = useSearchParams();
  const confirmationId = sp.get("confirmation_id") || "";
  const amountPaise = Number(sp.get("amount") || "0");
  const restaurant = sp.get("restaurant") || "Selected Kitchen";
  const city = sp.get("city") || "";
  const address = sp.get("address") || "";
  const highValueApproved = sp.get("high_value") === "1";

  const [paying, setPaying] = useState(false);
  const [error, setError] = useState("");
  const [placedOrderId, setPlacedOrderId] = useState<string | null>(null);
  const [placedOrderIds, setPlacedOrderIds] = useState<string[]>([]);

  const qrMatrix = useMemo(
    () => buildQrMatrix(`twiggy:${confirmationId}:${amountPaise}`),
    [confirmationId, amountPaise],
  );

  async function handleSimulatePay() {
    if (!confirmationId || paying) return;
    setPaying(true);
    setError("");
    try {
      const payload: Record<string, unknown> = {
        confirmation_id: confirmationId,
        high_value_approved: highValueApproved,
      };
      if (address.trim()) payload.delivery_address = address.trim();
      if (city.trim()) payload.delivery_city = city.trim();
      const order = await apiRequest<{ id: string; sibling_order_ids?: string[] }>("/api/v1/orders", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      notifyCartUpdated();
      const allIds =
        Array.isArray(order.sibling_order_ids) && order.sibling_order_ids.length > 0
          ? order.sibling_order_ids
          : [order.id];
      setPlacedOrderIds(allIds);
      setPlacedOrderId(order.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Payment simulation failed.");
    } finally {
      setPaying(false);
    }
  }

  if (!confirmationId) {
    return (
      <div
        className="mx-auto max-w-md space-y-4 rounded-2xl border p-8 text-center"
        style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
      >
        <h1 className="text-xl font-extrabold">No Active Payment Session</h1>
        <p className="text-sm" style={{ color: "var(--text-muted)" }}>
          Start checkout from your cart or Twiggy Genie to generate a payment QR code.
        </p>
        <Link
          href="/cart"
          className="inline-block rounded-xl px-5 py-2.5 text-sm font-bold text-white"
          style={{ backgroundColor: "var(--brand)" }}
        >
          Go to Cart
        </Link>
      </div>
    );
  }

  if (placedOrderId) {
    return (
      <div
        className="mx-auto max-w-md space-y-5 rounded-3xl border p-8 text-center shadow-sm"
        style={{ backgroundColor: "var(--surface)", borderColor: "#1BA672" }}
      >
        <div
          className="mx-auto flex h-14 w-14 items-center justify-center rounded-full text-2xl font-bold text-white"
          style={{ backgroundColor: "#1BA672" }}
        >
          ✓
        </div>
        <div className="space-y-1">
          <h1 className="text-2xl font-extrabold tracking-tight">Payment Successful!</h1>
          <p className="text-xs" style={{ color: "var(--text-muted)" }}>
            Simulated UPI payment confirmed · Order #{placedOrderId.slice(0, 8)}
          </p>
        </div>
        <div
          className="space-y-1.5 rounded-2xl border p-4 text-left text-xs"
          style={{ backgroundColor: "var(--bg)", borderColor: "var(--border)" }}
        >
          <div className="flex justify-between">
            <span style={{ color: "var(--text-muted)" }}>Restaurant</span>
            <span className="font-bold">{restaurant}</span>
          </div>
          <div className="flex justify-between">
            <span style={{ color: "var(--text-muted)" }}>Amount Paid</span>
            <span className="tabular font-extrabold">{formatINR(amountPaise)}</span>
          </div>
          <div className="flex justify-between">
            <span style={{ color: "var(--text-muted)" }}>Payment Mode</span>
            <span className="font-semibold">Simulated UPI / QR</span>
          </div>
        </div>
        <p className="text-[11px]" style={{ color: "var(--text-muted)" }}>
          Changed your mind before preparation starts? Review our{" "}
          <Link href="/legal/refund" className="font-semibold underline" style={{ color: "var(--brand)" }}>
            Refund &amp; Cancellation Policy
          </Link>
          .
        </p>
        <div className="flex flex-col gap-2">
          {placedOrderIds.length > 1 ? (
            placedOrderIds.map((oid, idx) => (
              <Link
                key={oid}
                href={`/orders/${oid}`}
                className="w-full rounded-xl py-2.5 text-sm font-bold text-white"
                style={{ backgroundColor: "#1BA672" }}
              >
                Track Order #{idx + 1} ({oid.slice(0, 8)}) →
              </Link>
            ))
          ) : (
            <Link
              href={`/orders/${placedOrderId}`}
              className="w-full rounded-xl py-3 text-sm font-bold text-white"
              style={{ backgroundColor: "#1BA672" }}
            >
              Track Live Order →
            </Link>
          )}
          <Link
            href="/orders"
            className="w-full rounded-xl border py-2.5 text-xs font-semibold"
            style={{ borderColor: "var(--border)" }}
          >
            View All Orders
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-md space-y-5 py-4">
      <div
        className="space-y-5 rounded-3xl border p-6 text-center shadow-sm"
        style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
      >
        <div>
          <span
            className="rounded-full px-3 py-1 text-[10px] font-bold uppercase tracking-wide"
            style={{ backgroundColor: "var(--amber-soft)", color: "#92400e" }}
          >
            UPI / QR Payment
          </span>
          <h1 className="mt-3 text-2xl font-extrabold tracking-tight">{formatINR(amountPaise)}</h1>
          <p className="mt-1 text-xs" style={{ color: "var(--text-muted)" }}>
            {restaurant}
            {city ? ` · ${city}` : ""}
          </p>
        </div>

        <div className="mx-auto inline-block rounded-2xl border bg-white p-3 shadow-inner">
          <svg
            width={189}
            height={189}
            viewBox="0 0 21 21"
            role="img"
            aria-label="Simulated UPI Payment QR Code"
          >
            <rect width="21" height="21" fill="#ffffff" />
            {qrMatrix.map((row, r) =>
              row.map((cell, c) =>
                cell ? <rect key={`${r}-${c}`} x={c} y={r} width="1" height="1" fill="#111827" /> : null,
              ),
            )}
          </svg>
        </div>

        <p className="text-[11px]" style={{ color: "var(--text-muted)" }}>
          Demo environment: no real money is deducted. Tap{" "}
          <strong>Simulate Pay Now</strong> to complete your order safely.
        </p>

        {error && (
          <div
            className="rounded-xl px-3 py-2 text-xs"
            style={{ backgroundColor: "var(--danger-soft)", color: "var(--danger)" }}
          >
            {error}
          </div>
        )}

        <div className="space-y-2">
          <button
            type="button"
            disabled={paying}
            onClick={() => void handleSimulatePay()}
            className="w-full rounded-xl py-3 text-sm font-extrabold text-white transition hover:opacity-95 disabled:opacity-50"
            style={{ backgroundColor: "#1BA672" }}
          >
            {paying ? "Confirming payment..." : `Pay Now ${formatINR(amountPaise)}`}
          </button>
          <Link
            href="/cart"
            className="block w-full rounded-xl border py-2.5 text-xs font-semibold"
            style={{ borderColor: "var(--border)" }}
          >
            Cancel Payment
          </Link>
        </div>

        <div className="border-t pt-3 text-[11px]" style={{ borderColor: "var(--border)", color: "var(--text-muted)" }}>
          Protected checkout ·{" "}
          <Link href="/legal/refund" className="font-semibold underline" style={{ color: "var(--brand)" }}>
            Refund Policy
          </Link>
        </div>
      </div>
    </div>
  );
}

export default function PaymentPage() {
  return (
    <Suspense fallback={<div className="mx-auto max-w-md skeleton h-96 rounded-3xl" />}>
      <PaymentContent />
    </Suspense>
  );
}
