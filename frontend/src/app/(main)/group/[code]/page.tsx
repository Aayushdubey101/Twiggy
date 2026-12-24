"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { apiRequest, formatINR } from "@/lib/api-client";

interface GroupItem {
  key: string;
  participant_name: string;
  menu_item_id: string;
  dish_name: string;
  quantity: number;
  unit_price_paise: number;
  line_total_paise: number;
}

interface GroupOrderData {
  code: string;
  title: string;
  host_name: string;
  restaurant_id: string | null;
  restaurant_name: string | null;
  city: string;
  items: GroupItem[];
  subtotal_paise: number;
}

interface MenuItemLite {
  id: string;
  name: string;
  price_paise: number;
  diet_type: string;
  is_available: boolean;
}

export default function GroupOrderPage() {
  const params = useParams<{ code: string }>();
  const [group, setGroup] = useState<GroupOrderData | null>(null);
  const [menuItems, setMenuItems] = useState<MenuItemLite[]>([]);
  const [participantName, setParticipantName] = useState("");
  const [copied, setCopied] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState("");

  const loadGroup = useCallback(async () => {
    if (!params?.code) return;
    try {
      const data = await apiRequest<GroupOrderData>(`/api/v1/group-orders/${params.code}`);
      setGroup(data);
      if (data.restaurant_id) {
        const menuRes = await apiRequest<{ items: MenuItemLite[] }>(
          `/api/v1/restaurants/${data.restaurant_id}/menu`,
        );
        setMenuItems(menuRes.items.filter((i) => i.is_available).slice(0, 20));
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Group order not found or expired.");
    }
  }, [params?.code]);

  useEffect(() => {
    void loadGroup();
  }, [loadGroup]);

  async function addItem(menuItemId: string) {
    if (!group) return;
    const name = participantName.trim();
    if (!name) {
      setError("Enter your name first so your friends know who added each dish.");
      return;
    }
    setError("");
    setBusyId(menuItemId);
    try {
      const updated = await apiRequest<GroupOrderData>(`/api/v1/group-orders/${group.code}/items`, {
        method: "POST",
        body: JSON.stringify({
          participant_name: name,
          menu_item_id: menuItemId,
          quantity: 1,
        }),
      });
      setGroup(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not add item.");
    } finally {
      setBusyId(null);
    }
  }

  async function removeItem(itemKey: string) {
    if (!group) return;
    try {
      const updated = await apiRequest<GroupOrderData>(
        `/api/v1/group-orders/${group.code}/items/${itemKey}`,
        { method: "DELETE" },
      );
      setGroup(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not remove item.");
    }
  }

  async function copyLink() {
    if (typeof window === "undefined") return;
    await navigator.clipboard.writeText(window.location.href).catch(() => {});
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }

  if (error && !group) {
    return (
      <div
        className="mx-auto max-w-lg space-y-3 rounded-2xl border p-8 text-center"
        style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
      >
        <h1 className="text-xl font-bold">Group Order</h1>
        <p className="text-sm" style={{ color: "var(--danger)" }}>
          {error}
        </p>
        <Link href="/" className="text-sm font-semibold underline" style={{ color: "var(--brand)" }}>
          Browse Restaurants
        </Link>
      </div>
    );
  }

  if (!group) {
    return <div className="mx-auto max-w-4xl skeleton h-64 rounded-2xl" />;
  }

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight">{group.title}</h1>
          <p className="text-sm" style={{ color: "var(--text-muted)" }}>
            Hosted by <strong>{group.host_name}</strong> ·{" "}
            {group.restaurant_name ? `${group.restaurant_name} (${group.city})` : group.city}
          </p>
        </div>
        <button
          type="button"
          onClick={() => void copyLink()}
          className="rounded-xl px-4 py-2 text-xs font-bold text-white"
          style={{ backgroundColor: "var(--brand)" }}
        >
          {copied ? "Link Copied!" : "Copy Share Link"}
        </button>
      </div>

      {error && (
        <div
          className="rounded-xl px-4 py-3 text-sm"
          style={{ backgroundColor: "var(--danger-soft)", color: "var(--danger)" }}
        >
          {error}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-12">
        <section
          className="space-y-4 rounded-2xl border p-5 lg:col-span-7"
          style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
        >
          <div>
            <label htmlFor="group-name" className="mb-1 block text-xs font-bold uppercase tracking-wide">
              Your Name
            </label>
            <input
              id="group-name"
              type="text"
              value={participantName}
              onChange={(e) => setParticipantName(e.target.value)}
              placeholder="e.g. Rohan, Priya"
              className="w-full rounded-xl border px-3.5 py-2 text-sm"
              style={{ borderColor: "var(--border)", backgroundColor: "var(--bg)" }}
            />
          </div>

          <h2 className="text-sm font-bold">Add dishes from {group.restaurant_name ?? "menu"}</h2>
          {menuItems.length === 0 ? (
            <p className="text-xs" style={{ color: "var(--text-muted)" }}>
              No menu items loaded yet.
            </p>
          ) : (
            <ul className="divide-y" style={{ borderColor: "var(--border)" }}>
              {menuItems.map((item) => (
                <li key={item.id} className="flex items-center justify-between gap-3 py-2.5">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-semibold">{item.name}</p>
                    <p className="tabular text-xs" style={{ color: "var(--text-muted)" }}>
                      {formatINR(item.price_paise)} · {item.diet_type}
                    </p>
                  </div>
                  <button
                    type="button"
                    disabled={busyId === item.id}
                    onClick={() => void addItem(item.id)}
                    className="shrink-0 rounded-lg border px-3 py-1 text-xs font-bold disabled:opacity-50"
                    style={{ borderColor: "var(--brand)", color: "var(--brand)" }}
                  >
                    {busyId === item.id ? "..." : "ADD"}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>

        <aside
          className="space-y-4 rounded-2xl border p-5 lg:col-span-5"
          style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
        >
          <h2 className="text-base font-bold">Shared Cart ({group.items.length})</h2>
          {group.items.length === 0 ? (
            <p className="text-sm" style={{ color: "var(--text-muted)" }}>
              No items yet. Share this link with friends to start adding!
            </p>
          ) : (
            <ul className="divide-y" style={{ borderColor: "var(--border)" }}>
              {group.items.map((item) => (
                <li key={item.key} className="flex items-center justify-between gap-2 py-2.5 text-sm">
                  <div className="min-w-0">
                    <p className="truncate font-semibold">
                      {item.quantity}x {item.dish_name}
                    </p>
                    <p className="text-xs" style={{ color: "var(--text-muted)" }}>
                      Added by {item.participant_name}
                    </p>
                  </div>
                  <div className="flex shrink-0 items-center gap-2">
                    <span className="tabular font-bold">{formatINR(item.line_total_paise)}</span>
                    <button
                      type="button"
                      onClick={() => void removeItem(item.key)}
                      className="text-xs underline"
                      style={{ color: "var(--danger)" }}
                    >
                      Remove
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          )}
          <div className="tabular flex justify-between border-t pt-3 text-base font-extrabold" style={{ borderColor: "var(--border)" }}>
            <span>Group Subtotal</span>
            <span>{formatINR(group.subtotal_paise)}</span>
          </div>
        </aside>
      </div>
    </div>
  );
}
