"use client";

import Link from "next/link";
import { FormEvent, Suspense, useCallback, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { ApiError, apiRequest, formatINR, getStoredToken } from "@/lib/api-client";

interface OrderLite {
  id: string;
  restaurant_name?: string | null;
  status: string;
  total_paise: number;
  created_at: string;
}

interface SupportTicket {
  id: string;
  ticket_code: string;
  order_id: string;
  restaurant_name?: string | null;
  category: string;
  description: string;
  status: string;
  resolution_note?: string | null;
  created_at: string;
}

const CATEGORIES = [
  { value: "late_delivery", label: "Late Delivery" },
  { value: "missing_item", label: "Missing Item" },
  { value: "wrong_item", label: "Wrong Item Delivered" },
  { value: "quality", label: "Food Quality / Packaging" },
  { value: "payment_refund", label: "Payment / Refund Query" },
  { value: "other", label: "Other Issue" },
] as const;

function SupportContent() {
  const sp = useSearchParams();
  const initialOrderId = sp.get("order_id") || "";

  const [orders, setOrders] = useState<OrderLite[]>([]);
  const [tickets, setTickets] = useState<SupportTicket[]>([]);
  const [orderId, setOrderId] = useState(initialOrderId);
  const [category, setCategory] = useState<string>("payment_refund");
  const [description, setDescription] = useState("");
  const [requiresAuth, setRequiresAuth] = useState(false);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const loadData = useCallback(async () => {
    setLoading(true);
    setError("");
    if (!getStoredToken()) {
      setRequiresAuth(true);
      setLoading(false);
      return;
    }
    setRequiresAuth(false);
    try {
      const [ordList, tktList] = await Promise.all([
        apiRequest<OrderLite[]>("/api/v1/orders?limit=30"),
        apiRequest<SupportTicket[]>("/api/v1/support/tickets"),
      ]);
      setOrders(ordList);
      setTickets(tktList);
      setOrderId((prev) => prev || initialOrderId || (ordList[0]?.id ?? ""));
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        setRequiresAuth(true);
      } else {
        setError(err instanceof Error ? err.message : "Could not load support center.");
      }
    } finally {
      setLoading(false);
    }
  }, [initialOrderId]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError("");
    setSuccess("");
    if (!orderId) {
      setError("Please select a confirmed order to raise a support ticket.");
      return;
    }
    if (description.trim().length < 5) {
      setError("Please describe your issue (at least 5 characters).");
      return;
    }
    setSubmitting(true);
    try {
      const created = await apiRequest<SupportTicket>("/api/v1/support/tickets", {
        method: "POST",
        body: JSON.stringify({
          order_id: orderId,
          category,
          description: description.trim(),
        }),
      });
      setTickets((prev) => [created, ...prev]);
      setDescription("");
      setSuccess(`Complaint registered! Ticket ID: ${created.ticket_code}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not register complaint.");
    } finally {
      setSubmitting(false);
    }
  }

  if (loading) {
    return <div className="mx-auto max-w-4xl skeleton h-80 rounded-2xl" />;
  }

  if (requiresAuth) {
    return (
      <div
        className="mx-auto max-w-lg space-y-4 rounded-2xl border p-8 text-center"
        style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
      >
        <h1 className="text-xl font-extrabold">Help &amp; Support Center</h1>
        <p className="text-sm" style={{ color: "var(--text-muted)" }}>
          Please sign in to raise a complaint or track refund queries for your orders.
        </p>
        <Link
          href="/login"
          className="inline-block rounded-xl px-5 py-2.5 text-sm font-bold text-white"
          style={{ backgroundColor: "var(--brand)" }}
        >
          Sign In
        </Link>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight">Help &amp; Support Center</h1>
          <p className="text-sm" style={{ color: "var(--text-muted)" }}>
            Raise a complaint tied to any confirmed order or check your refund status.
          </p>
        </div>
        <div className="flex gap-2">
          <Link
            href="/legal/refund"
            className="rounded-xl border px-3.5 py-2 text-xs font-semibold"
            style={{ borderColor: "var(--border)" }}
          >
            Refund Policy
          </Link>
          <Link
            href="/genie"
            className="rounded-xl px-3.5 py-2 text-xs font-bold text-white"
            style={{ backgroundColor: "var(--brand)" }}
          >
            Ask Genie
          </Link>
        </div>
      </div>

      {error && (
        <div
          className="rounded-xl px-4 py-3 text-xs font-medium"
          style={{ backgroundColor: "var(--danger-soft)", color: "var(--danger)" }}
        >
          {error}
        </div>
      )}
      {success && (
        <div
          className="rounded-xl px-4 py-3 text-xs font-bold"
          style={{ backgroundColor: "#dcfce7", color: "#15803d" }}
        >
          {success}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-12">
        <form
          onSubmit={handleSubmit}
          className="space-y-4 rounded-2xl border p-5 shadow-sm lg:col-span-5"
          style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
        >
          <h2 className="text-base font-bold">Register a Complaint</h2>

          <div className="space-y-1">
            <label htmlFor="support-order" className="text-xs font-semibold">
              Select Order (Required)
            </label>
            <select
              id="support-order"
              required
              value={orderId}
              onChange={(e) => setOrderId(e.target.value)}
              className="w-full rounded-xl border px-3 py-2 text-xs"
              style={{ borderColor: "var(--border)", backgroundColor: "var(--bg)" }}
            >
              {orders.length === 0 && <option value="">No orders found</option>}
              {orders.map((o) => (
                <option key={o.id} value={o.id}>
                  #{o.id.slice(0, 8)} · {o.restaurant_name ?? "Kitchen"} ({o.status}) ·{" "}
                  {formatINR(o.total_paise)}
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-1">
            <label htmlFor="support-category" className="text-xs font-semibold">
              Issue Category
            </label>
            <select
              id="support-category"
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="w-full rounded-xl border px-3 py-2 text-xs"
              style={{ borderColor: "var(--border)", backgroundColor: "var(--bg)" }}
            >
              {CATEGORIES.map((c) => (
                <option key={c.value} value={c.value}>
                  {c.label}
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-1">
            <label htmlFor="support-desc" className="text-xs font-semibold">
              Describe Your Issue
            </label>
            <textarea
              id="support-desc"
              required
              minLength={5}
              rows={4}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Explain what happened with your order or refund..."
              className="w-full rounded-xl border p-3 text-xs"
              style={{ borderColor: "var(--border)", backgroundColor: "var(--bg)" }}
            />
          </div>

          <button
            type="submit"
            disabled={submitting || orders.length === 0}
            className="w-full rounded-xl py-2.5 text-sm font-bold text-white disabled:opacity-50"
            style={{ backgroundColor: "var(--brand)" }}
          >
            {submitting ? "Submitting..." : "Submit Support Ticket"}
          </button>
        </form>

        <section
          className="space-y-4 rounded-2xl border p-5 shadow-sm lg:col-span-7"
          style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
        >
          <h2 className="text-base font-bold">Your Support Tickets ({tickets.length})</h2>
          {tickets.length === 0 ? (
            <p className="text-xs" style={{ color: "var(--text-muted)" }}>
              No support tickets raised yet. If anything goes wrong with an order, submit a ticket here or ask Twiggy Genie.
            </p>
          ) : (
            <div className="space-y-3">
              {tickets.map((t) => (
                <article
                  key={t.id}
                  className="space-y-1.5 rounded-xl border p-3.5 text-xs"
                  style={{ borderColor: "var(--border)", backgroundColor: "var(--bg)" }}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-mono font-bold">{t.ticket_code}</span>
                    <span
                      className="rounded-full px-2.5 py-0.5 text-[10px] font-bold"
                      style={{
                        backgroundColor: t.status === "RESOLVED" ? "#dcfce7" : "var(--brand-soft)",
                        color: t.status === "RESOLVED" ? "#15803d" : "var(--brand)",
                      }}
                    >
                      {t.status.replaceAll("_", " ")}
                    </span>
                  </div>
                  <div className="font-semibold">
                    {t.restaurant_name ?? "Order"} ·{" "}
                    <Link href={`/orders/${t.order_id}`} className="underline" style={{ color: "var(--brand)" }}>
                      #{t.order_id.slice(0, 8)}
                    </Link>{" "}
                    · {t.category.replaceAll("_", " ")}
                  </div>
                  <p style={{ color: "var(--text-muted)" }}>{t.description}</p>
                  {t.resolution_note && (
                    <p className="text-[11px] font-medium" style={{ color: "#15803d" }}>
                      {t.resolution_note}
                    </p>
                  )}
                </article>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}

export default function SupportPage() {
  return (
    <Suspense fallback={<div className="mx-auto max-w-4xl skeleton h-80 rounded-2xl" />}>
      <SupportContent />
    </Suspense>
  );
}
