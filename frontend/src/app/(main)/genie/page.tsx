"use client";

import Link from "next/link";
import { FormEvent, Fragment, useEffect, useRef, useState } from "react";
import { GenieCardsList } from "@/components/genie/genie-cards";
import { apiRequest, formatINR, getStoredToken } from "@/lib/api-client";
import { streamGenieChat } from "@/lib/genie-stream";
import { notifyCartUpdated } from "@/lib/events";
import type { GenieCard, ToolTraceItem } from "@/types/restaurant.types";

interface UserProfileLite {
  full_name: string;
  city: string;
  diet?: string;
}

interface MessageItem {
  id: string;
  role: "user" | "assistant";
  text: string;
  toolTrace?: ToolTraceItem[];
  cards?: GenieCard[];
  grounded?: boolean;
}

const QUICK_PROMPTS = [
  "Find top pure veg restaurants here",
  "Suggest a Jain thali under ₹400",
  "Show my cart",
  "Preview my order",
];

function renderFormattedText(text: string) {
  const parts = text.split(/(\*\*[^*]+\*\*)/g);
  return parts.map((part, idx) => {
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return <strong key={idx}>{part.slice(2, -2)}</strong>;
    }
    return <Fragment key={idx}>{part}</Fragment>;
  });
}

export default function GeniePage() {
  const [messages, setMessages] = useState<MessageItem[]>([
    {
      id: "welcome",
      role: "assistant",
      text: "Namaste! Ask me to discover restaurants, check safe menus, manage your cart, or preview an order.",
    },
  ]);
  const [input, setInput] = useState("");
  const [conversationId, setConversationId] = useState<string | undefined>();
  const [cartCount, setCartCount] = useState(0);
  const [cartSubtotal, setCartSubtotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const orderStatusMapRef = useRef<Record<string, string>>({});
  const ordersSeededRef = useRef(false);

  useEffect(() => {
    if (!getStoredToken()) return;
    let cancelled = false;
    void apiRequest<UserProfileLite>("/api/v1/profile")
      .then((profile) => {
        if (cancelled) return;
        const firstName = profile.full_name.split(" ")[0];
        const dietText = profile.diet ? ` and ${profile.diet} preference` : "";
        setMessages((prev) =>
          prev.length === 1 && prev[0].id === "welcome"
            ? [
                {
                  id: "welcome",
                  role: "assistant",
                  text: `Namaste **${firstName}**! I already have your location (**${profile.city}**)${dietText}. Ask me to discover restaurants, filter dishes, add to cart, or track your live order.`,
                },
              ]
            : prev,
        );
      })
      .catch(() => {
        // Keep static greeting when profile cannot be loaded
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    let cancelled = false;
    async function pollOrders() {
      if (!getStoredToken()) {
        ordersSeededRef.current = false;
        orderStatusMapRef.current = {};
        return;
      }
      try {
        const orders = await apiRequest<Array<Record<string, unknown>>>(
          "/api/v1/orders?limit=5",
        );
        if (cancelled || !Array.isArray(orders)) return;
        if (!ordersSeededRef.current) {
          const seed: Record<string, string> = {};
          for (const ord of orders) {
            const id = String(ord.id ?? "");
            if (id) seed[id] = String(ord.status ?? "");
          }
          orderStatusMapRef.current = seed;
          ordersSeededRef.current = true;
          return;
        }

        const updates: Array<Record<string, unknown>> = [];
        for (const ord of orders) {
          const id = String(ord.id ?? "");
          const status = String(ord.status ?? "");
          if (!id || !status) continue;
          const prev = orderStatusMapRef.current[id];
          if (prev !== status) {
            orderStatusMapRef.current[id] = status;
            if (prev !== undefined) {
              updates.push(ord);
            }
          }
        }

        if (updates.length > 0) {
          setMessages((prev) => [
            ...prev,
            ...updates.map((ord) => {
              const prettyStatus = String(ord.status ?? "").replaceAll("_", " ");
              const restName = String(ord.restaurant_name ?? "your restaurant");
              return {
                id: `live-${String(ord.id)}-${String(ord.status)}-${Date.now()}`,
                role: "assistant" as const,
                text: `Live order update: Your order at **${restName}** is now **${prettyStatus}**.`,
                cards: [{ card_type: "order_status" as const, data: ord }],
              };
            }),
          ]);
        }
      } catch {
        // Silent fail-open during background polling
      }
    }

    void pollOrders();
    const timer = window.setInterval(() => void pollOrders(), 5000);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, []);

  async function sendPrompt(text: string) {
    const trimmed = text.trim();
    if (!trimmed || loading) return;

    setError("");
    setMessages((prev) => [...prev, { id: `u-${Date.now()}`, role: "user", text: trimmed }]);
    setInput("");
    setLoading(true);

    const assistantId = `a-${Date.now()}`;
    let messageInserted = false;
    const ensureAssistantMessage = () => {
      if (messageInserted) return;
      messageInserted = true;
      setMessages((prev) => [
        ...prev,
        { id: assistantId, role: "assistant", text: "", toolTrace: [], cards: [], grounded: true },
      ]);
    };

    try {
      await streamGenieChat(trimmed, conversationId, {
        onTool: (trace) => {
          ensureAssistantMessage();
          setMessages((prev) =>
            prev.map((m) =>
              m.id === assistantId ? { ...m, toolTrace: [...(m.toolTrace ?? []), trace] } : m,
            ),
          );
        },
        onDelta: (chunk) => {
          ensureAssistantMessage();
          setMessages((prev) =>
            prev.map((m) =>
              m.id === assistantId ? { ...m, text: m.text + chunk } : m,
            ),
          );
        },
        onDone: (meta) => {
          ensureAssistantMessage();
          setConversationId(meta.conversation_id);
          setCartCount(meta.cart_item_count);
          setCartSubtotal(meta.cart_subtotal_paise);
          notifyCartUpdated();
          setMessages((prev) =>
            prev.map((m) =>
              m.id === assistantId
                ? { ...m, cards: meta.cards ?? [], grounded: meta.grounded ?? true }
                : m,
            ),
          );
        },
      });
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not reach Genie. Please sign in first.",
      );
    } finally {
      setLoading(false);
    }
  }

  async function quickAddFromCard(menuItemId: string, dishName: string) {
    setError("");
    try {
      const cart = await apiRequest<{ item_count: number; subtotal_paise: number }>(
        "/api/v1/cart/items",
        {
          method: "POST",
          body: JSON.stringify({ menu_item_id: menuItemId, quantity: 1 }),
        },
      );
      setCartCount(cart.item_count);
      setCartSubtotal(cart.subtotal_paise);
      notifyCartUpdated();
      setMessages((prev) => [
        ...prev,
        {
          id: `sys-${Date.now()}`,
          role: "assistant",
          text: `Added **${dishName}** to your cart. Tap **Review & Confirm Order** or ask me to preview your order.`,
        },
      ]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not add dish to cart");
    }
  }

  async function confirmOrderFromCard(confirmationId: string) {
    setError("");
    try {
      const order = await apiRequest<Record<string, unknown>>("/api/v1/orders", {
        method: "POST",
        body: JSON.stringify({ confirmation_id: confirmationId }),
      });
      const oid = String(order.id ?? "");
      if (oid) {
        orderStatusMapRef.current[oid] = String(order.status ?? "PLACED");
        ordersSeededRef.current = true;
      }
      setCartCount(0);
      setCartSubtotal(0);
      notifyCartUpdated();
      setMessages((prev) => [
        ...prev,
        {
          id: `ord-${Date.now()}`,
          role: "assistant",
          text: "Your order has been placed safely!",
          cards: [{ card_type: "order_status", data: order }],
        },
      ]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Order confirmation failed");
    }
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void sendPrompt(input);
  }

  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_300px]">
      <section
        className="flex min-h-[70vh] flex-col rounded-2xl border"
        style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
      >
        <div
          className="flex items-center justify-between border-b px-5 py-3"
          style={{ borderColor: "var(--border)" }}
        >
          <div>
            <h1 className="text-lg font-semibold">Twiggy Genie</h1>
            <p className="text-xs" style={{ color: "var(--text-muted)" }}>
              Every tool call is visible and backend guardrails stay enforced.
            </p>
          </div>
          <Link
            href="/cart"
            className="rounded-lg px-3 py-1.5 text-xs font-semibold text-white tabular"
            style={{ backgroundColor: "var(--brand)" }}
          >
            Cart ({cartCount}) · {formatINR(cartSubtotal)}
          </Link>
        </div>

        <div className="flex-1 space-y-4 overflow-y-auto p-5">
          {messages.map((msg) => (
            <div
              key={msg.id}
              className={`flex flex-col gap-2 ${msg.role === "user" ? "items-end" : "items-start"}`}
            >
              <div
                className="max-w-[85%] rounded-2xl px-4 py-3 text-sm whitespace-pre-wrap"
                style={{
                  backgroundColor:
                    msg.role === "user" ? "var(--brand)" : "var(--surface-muted)",
                  color: msg.role === "user" ? "#ffffff" : "var(--text)",
                }}
              >
                {renderFormattedText(msg.text)}
                {msg.grounded === false && (
                  <div
                    className="mt-1.5 text-[11px] font-semibold"
                    style={{ color: "#92400e" }}
                  >
                    Price text sanitized against verified menu data.
                  </div>
                )}
              </div>

              {msg.cards && msg.cards.length > 0 && (
                <GenieCardsList
                  messageId={msg.id}
                  cards={msg.cards}
                  onQuickAdd={(mid, dishName) => void quickAddFromCard(mid, dishName)}
                  onConfirmOrder={(confId) => void confirmOrderFromCard(confId)}
                />
              )}

              {msg.toolTrace && msg.toolTrace.length > 0 ? (
                <div className="flex flex-wrap gap-2">
                  {msg.toolTrace.map((trace, tIdx) => (
                    <span
                      key={tIdx}
                      className="rounded-full border px-2.5 py-1 text-xs"
                      style={{
                        borderColor: "var(--border)",
                        backgroundColor: "var(--brand-soft)",
                        color: "var(--brand)",
                      }}
                    >
                      {trace.tool_name}: {trace.summary || trace.status}
                    </span>
                  ))}
                </div>
              ) : null}
            </div>
          ))}

          {loading ? (
            <div className="skeleton h-12 w-2/3 rounded-2xl" aria-label="Thinking" />
          ) : null}
        </div>

        {error ? (
          <div
            className="mx-5 mb-2 rounded-lg px-3 py-2 text-xs"
            style={{ backgroundColor: "var(--danger-soft)", color: "var(--danger)" }}
          >
            {error}
          </div>
        ) : null}

        <div
          className="border-t p-4"
          style={{ borderColor: "var(--border)" }}
        >
          <div className="mb-3 flex flex-wrap gap-2">
            {QUICK_PROMPTS.map((chip) => (
              <button
                key={chip}
                type="button"
                onClick={() => void sendPrompt(chip)}
                className="rounded-full border px-3 py-1 text-xs hover:opacity-80"
                style={{ borderColor: "var(--border)", backgroundColor: "var(--bg)" }}
              >
                {chip}
              </button>
            ))}
          </div>

          <form onSubmit={handleSubmit} className="flex gap-2">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask for restaurants, dishes, diet-safe meals..."
              className="flex-1 rounded-xl border px-4 py-2.5 text-sm"
              style={{ borderColor: "var(--border)", backgroundColor: "var(--bg)" }}
            />
            <button
              type="submit"
              disabled={loading || !input.trim()}
              className="rounded-xl px-5 py-2.5 text-sm font-semibold text-white disabled:opacity-50"
              style={{ backgroundColor: "var(--brand)" }}
            >
              Send
            </button>
          </form>
        </div>
      </section>

      <aside className="space-y-4">
        <div
          className="rounded-2xl border p-4"
          style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
        >
          <h2 className="text-sm font-semibold">Live Cart Summary</h2>
          <p className="mt-2 text-2xl font-bold tabular">{formatINR(cartSubtotal)}</p>
          <p className="text-xs" style={{ color: "var(--text-muted)" }}>
            {cartCount} item(s) in cart
          </p>
          <Link
            href="/cart"
            className="mt-4 block w-full rounded-lg border px-3 py-2 text-center text-sm font-medium"
            style={{ borderColor: "var(--border)" }}
          >
            Review & Confirm Order
          </Link>
        </div>

        <div
          className="rounded-2xl border p-4 text-xs space-y-2"
          style={{
            backgroundColor: "var(--amber-soft)",
            borderColor: "var(--border)",
            color: "#78350f",
          }}
        >
          <p className="font-semibold">Safety Checkpoints</p>
          <ul className="list-disc pl-4 space-y-1">
            <li>Diet & allergen filters enforced in backend</li>
            <li>Unknown allergens blocked by default</li>
            <li>Preview + explicit confirmation required</li>
            <li>Extra approval above ₹2,000</li>
          </ul>
        </div>
      </aside>
    </div>
  );
}
