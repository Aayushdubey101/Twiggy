/**
 * Unified remaining ETA helper derived directly from the backend's
 * `estimated_delivery_minutes` and `created_at`, so Genie previews,
 * Genie order cards, `/orders`, and `/orders/[orderId]` always match.
 */
export function computeSyncedEtaMins(
  order: { estimated_delivery_minutes?: number | null; created_at?: string | null },
  status: string,
): number {
  const safeEta = Math.max(5, Number(order.estimated_delivery_minutes ?? 30));
  if (status === "DELIVERED" || status === "CANCELLED") return 0;
  const createdRaw = typeof order.created_at === "string" ? order.created_at : null;
  if (!createdRaw) return safeEta;
  const createdMs = new Date(createdRaw).getTime();
  if (!Number.isFinite(createdMs)) return safeEta;
  const remainingMs = Math.max(0, createdMs + safeEta * 60_000 - Date.now());
  return Math.max(1, Math.ceil(remainingMs / 60_000));
}
