"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { apiRequest, formatINR } from "@/lib/api-client";

interface RefundStep {
  key: string;
  label: string;
  detail: string;
  completed: boolean;
  timestamp: string | null;
}

interface RefundStatus {
  order_id: string;
  order_status: string;
  is_cancelled: boolean;
  refund_amount_paise: number;
  refund_ref_id: string | null;
  current_stage: string;
  summary: string;
  note: string;
  steps: RefundStep[];
}

export function RefundTimeline({ orderId }: { orderId: string }) {
  const [data, setData] = useState<RefundStatus | null>(null);

  useEffect(() => {
    let cancelled = false;
    let timer: number | undefined;

    async function fetchRefund() {
      try {
        const res = await apiRequest<RefundStatus>(`/api/v1/support/orders/${orderId}/refund`);
        if (cancelled) return;
        setData(res);
        if (res.current_stage === "CREDITED" && timer) {
          window.clearInterval(timer);
        }
      } catch {
        // Leave fallback copy visible on transient error.
      }
    }

    void fetchRefund();
    timer = window.setInterval(() => void fetchRefund(), 5000);
    return () => {
      cancelled = true;
      if (timer) window.clearInterval(timer);
    };
  }, [orderId]);

  if (!data || !data.is_cancelled) return null;

  return (
    <div
      className="w-full space-y-3 rounded-2xl border p-4 text-left text-xs"
      style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <div className="font-bold">Refund Status · {formatINR(data.refund_amount_paise)}</div>
          <div className="text-[11px]" style={{ color: "var(--text-muted)" }}>
            {data.refund_ref_id ? `Ref: ${data.refund_ref_id} · ` : ""}
            {data.note}
          </div>
        </div>
        <span
          className="rounded-full px-2.5 py-0.5 text-[10px] font-bold"
          style={{
            backgroundColor: data.current_stage === "CREDITED" ? "#dcfce7" : "var(--amber-soft)",
            color: data.current_stage === "CREDITED" ? "#15803d" : "#92400e",
          }}
        >
          {data.current_stage === "CREDITED" ? "REFUND CREDITED" : data.current_stage}
        </span>
      </div>

      <p className="text-[11px] font-medium" style={{ color: data.current_stage === "CREDITED" ? "#15803d" : "var(--text)" }}>
        {data.summary}
      </p>

      <ol className="space-y-2 border-l-2 pl-4" style={{ borderColor: "var(--border)" }}>
        {data.steps.map((step) => (
          <li key={step.key} className="relative space-y-0.5">
            <span
              className="absolute -left-[22px] top-1 inline-flex h-3 w-3 items-center justify-center rounded-full"
              style={{
                backgroundColor: step.completed ? "#1BA672" : "var(--border)",
              }}
            />
            <div className="font-bold" style={{ color: step.completed ? "var(--text)" : "var(--text-muted)" }}>
              {step.completed ? "✓ " : ""}{step.label}
            </div>
            <div className="text-[10px]" style={{ color: "var(--text-muted)" }}>
              {step.detail}
            </div>
          </li>
        ))}
      </ol>

      <div className="flex flex-wrap justify-end gap-2 pt-1">
        <Link
          href={`/support?order_id=${orderId}`}
          className="rounded-lg border px-3 py-1.5 text-[11px] font-semibold"
          style={{ borderColor: "var(--border)" }}
        >
          Need Help? Raise Ticket
        </Link>
      </div>
    </div>
  );
}
