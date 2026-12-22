"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { FormEvent, Fragment, useEffect, useRef, useState } from "react";
import { apiRequest, formatINR, getStoredToken } from "@/lib/api-client";
import { GenieCardsList } from "@/components/genie/genie-cards";
import { streamGenieChat } from "@/lib/genie-stream";
import { notifyCartUpdated } from "@/lib/events";
import type { GenieCard, ToolTraceItem } from "@/types/restaurant.types";

interface UserProfileLite {
  full_name: string;
  city: string;
  diet?: string;
}

interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  traces?: ToolTraceItem[];
  cards?: GenieCard[];
  grounded?: boolean;
}

const QUICK_PROMPTS = [
  "Top 3 open veg restaurants here",
  "Suggest a Jain dinner under ₹400",
  "Show my cart & preview order",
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

export function FloatingGenie() {
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [cartCount, setCartCount] = useState(0);
  const [cartSubtotal, setCartSubtotal] = useState(0);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [failureCount, setFailureCount] = useState(0);
  const [unreadCount, setUnreadCount] = useState(0);
  const [profile, setProfile] = useState<UserProfileLite | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);
  const openRef = useRef(open);
  const orderStatusMapRef = useRef<Record<string, string>>({});
  const ordersSeededRef = useRef(false);

  useEffect(() => {
    openRef.current = open;
    if (open) {
      setUnreadCount(0);
      if (getStoredToken() && !profile) {
        void apiRequest<UserProfileLite>("/api/v1/profile")
          .then((data) => setProfile(data))
          .catch(() => {
            // Leave static greeting if profile fetch fails
          });
      }
    }
  }, [open, profile]);

  useEffect(() => {
    const onOpen = () => {
      setOpen(true);
      setUnreadCount(0);
    };
    window.addEventListener("twiggy:open-genie", onOpen);
    return () => window.removeEventListener("twiggy:open-genie", onOpen);
  }, []);

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages, sending, open]);

  // Live order status watcher: appends real Kafka-driven order updates into chat
  // and increments the +N unread badge whenever the floating widget is closed.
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
        if (cancelled || !Array.isArray(orders)) {
          return;
        }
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
                content: `Live order update: Your order at **${restName}** is now **${prettyStatus}**.`,
                cards: [{ card_type: "order_status" as const, data: ord }],
              };
            }),
          ]);
          if (!openRef.current) {
            setUnreadCount((prev) => prev + updates.length);
          }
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

  async function sendMessage(text: string) {
    const trimmed = text.trim();
    if (!trimmed || sending) {
      return;
    }
    if (!getStoredToken()) {
      setError("Please sign in first so Genie can use your preferences & cart.");
      return;
    }

    setError(null);
    setMessages((prev) => [...prev, { id: `u-${Date.now()}`, role: "user", content: trimmed }]);
    setInput("");
    setSending(true);

    const assistantId = `a-${Date.now()}`;
    let messageInserted = false;
    const ensureAssistantMessage = () => {
      if (messageInserted) return;
      messageInserted = true;
      setMessages((prev) => [
        ...prev,
        { id: assistantId, role: "assistant", content: "", traces: [], cards: [], grounded: true },
      ]);
    };

    try {
      await streamGenieChat(trimmed, conversationId, {
        onTool: (trace) => {
          ensureAssistantMessage();
          setMessages((prev) =>
            prev.map((m) =>
              m.id === assistantId ? { ...m, traces: [...(m.traces ?? []), trace] } : m,
            ),
          );
        },
        onDelta: (chunk) => {
          ensureAssistantMessage();
          setMessages((prev) =>
            prev.map((m) =>
              m.id === assistantId ? { ...m, content: m.content + chunk } : m,
            ),
          );
        },
        onDone: (meta) => {
          ensureAssistantMessage();
          setConversationId(meta.conversation_id);
          setCartCount(meta.cart_item_count);
          setCartSubtotal(meta.cart_subtotal_paise);
          setFailureCount(0);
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
      setFailureCount((prev) => prev + 1);
      setError(err instanceof Error ? err.message : "Failed to reach Genie");
    } finally {
      setSending(false);
    }
  }

  async function quickAddFromCard(menuItemId: string, dishName: string) {
    setError(null);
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
          content: `Added **${dishName}** to your cart. Tap **View Cart** or ask me to preview your order.`,
        },
      ]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not add dish to cart");
    }
  }

  async function confirmOrderFromCard(confirmationId: string) {
    setError(null);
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
          content: "Your order has been placed safely!",
          cards: [{ card_type: "order_status", data: order }],
        },
      ]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Order confirmation failed");
    }
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    void sendMessage(input);
  }

  if (pathname === "/genie") {
    return null;
  }

  return (
    <div className="fixed bottom-4 right-4 z-50 flex flex-col items-end gap-3">
      {open && (
        <section
          aria-label="Twiggy Genie Assistant Popup"
          className="flex h-[520px] max-h-[78vh] w-[calc(100vw-2rem)] max-w-[400px] flex-col overflow-hidden rounded-2xl border shadow-2xl"
          style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
        >
          <div
            className="flex items-center justify-between border-b px-4 py-3 text-white"
            style={{ backgroundColor: "var(--brand)", borderColor: "var(--border)" }}
          >
            <div className="flex items-center gap-2">
              <span className="inline-flex h-7 w-7 items-center justify-center rounded-full bg-white/20 text-xs font-bold">
                G
              </span>
              <div>
                <h2 className="text-sm font-semibold leading-tight">Twiggy Genie</h2>
                <p className="text-[11px] text-white/80">AI Ordering Copilot</p>
              </div>
            </div>
            <div className="flex items-center gap-2">
              <Link
                href="/genie"
                onClick={() => setOpen(false)}
                className="rounded-md bg-white/15 px-2 py-1 text-[11px] font-medium hover:bg-white/25"
              >
                Expand
              </Link>
              <button
                type="button"
                aria-label="Close Genie popup"
                onClick={() => setOpen(false)}
                className="rounded-md px-2 py-1 text-sm font-bold hover:bg-white/15"
              >
                ×
              </button>
            </div>
          </div>

          <div ref={scrollRef} className="flex-1 space-y-3 overflow-y-auto p-3.5">
            {messages.length === 0 ? (
              <div className="space-y-3">
                <p className="text-xs leading-relaxed" style={{ color: "var(--text-muted)" }}>
                  {profile
                    ? `Hi ${profile.full_name.split(" ")[0]}! I already have your location (${profile.city})${
                        profile.diet ? ` and ${profile.diet} preference` : ""
                      }. Ask me for top-rated restaurants, dishes, add to cart, or track your order.`
                    : "Ask me to find restaurants, filter by veg/Jain/allergens, add dishes to your cart, or preview & place your order safely."}
                </p>
                <div className="flex flex-col gap-1.5">
                  {QUICK_PROMPTS.map((q) => (
                    <button
                      key={q}
                      type="button"
                      onClick={() => void sendMessage(q)}
                      className="rounded-xl border px-3 py-2 text-left text-xs font-medium transition hover:opacity-85"
                      style={{
                        backgroundColor: "var(--surface-muted)",
                        borderColor: "var(--border)",
                      }}
                    >
                      {q}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              messages.map((msg) => (
                <div
                  key={msg.id}
                  className={`flex flex-col gap-1.5 ${
                    msg.role === "user" ? "items-end" : "items-start"
                  }`}
                >
                  <div
                    className="max-w-[88%] whitespace-pre-wrap rounded-2xl px-3.5 py-2.5 text-xs leading-relaxed"
                    style={
                      msg.role === "user"
                        ? { backgroundColor: "var(--brand)", color: "#ffffff" }
                        : {
                            backgroundColor: "var(--surface-muted)",
                            borderColor: "var(--border)",
                          }
                    }
                  >
                    {renderFormattedText(msg.content)}
                    {msg.grounded === false && (
                      <div
                        className="mt-1.5 text-[10px] font-semibold"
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
                      onNavigate={() => setOpen(false)}
                    />
                  )}
                  {msg.traces && msg.traces.length > 0 && (
                    <div className="flex max-w-[90%] flex-wrap gap-1">
                      {msg.traces.map((trace, i) => (
                        <span
                          key={`${msg.id}-t-${i}`}
                          className="rounded-full px-2 py-0.5 text-[10px] font-medium"
                          style={{
                            backgroundColor: "var(--brand-soft)",
                            color: "var(--brand)",
                          }}
                        >
                          {trace.tool_name}: {trace.summary}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              ))
            )}
            {sending && (
              <div
                className="inline-block rounded-xl px-3 py-2 text-xs"
                style={{ backgroundColor: "var(--surface-muted)", color: "var(--text-muted)" }}
              >
                Genie is thinking & checking restaurants...
              </div>
            )}
          </div>

          {error && (
            <div
              className="mx-3 mb-2 space-y-1.5 rounded-lg px-2.5 py-2 text-[11px]"
              style={{ backgroundColor: "var(--danger-soft)", color: "var(--danger)" }}
            >
              <div>
                {error}{" "}
                {!getStoredToken() && (
                  <Link href="/login" onClick={() => setOpen(false)} className="underline">
                    Sign in
                  </Link>
                )}
              </div>
              {failureCount >= 2 && (
                <div className="flex flex-wrap items-center gap-1.5 pt-1">
                  <Link
                    href="/search"
                    onClick={() => setOpen(false)}
                    className="rounded border bg-white px-2 py-0.5 text-[10px] font-bold"
                    style={{ borderColor: "var(--border)", color: "var(--text)" }}
                  >
                    Search
                  </Link>
                  <Link
                    href="/cart"
                    onClick={() => setOpen(false)}
                    className="rounded border bg-white px-2 py-0.5 text-[10px] font-bold"
                    style={{ borderColor: "var(--border)", color: "var(--text)" }}
                  >
                    Cart
                  </Link>
                  <Link
                    href="/orders"
                    onClick={() => setOpen(false)}
                    className="rounded border bg-white px-2 py-0.5 text-[10px] font-bold"
                    style={{ borderColor: "var(--border)", color: "var(--text)" }}
                  >
                    Track Order
                  </Link>
                  <span className="text-[10px] font-semibold">
                    · Need help? Contact Human Support
                  </span>
                </div>
              )}
            </div>
          )}

          {cartCount > 0 && (
            <div
              className="flex items-center justify-between border-t px-3.5 py-2 text-xs"
              style={{ backgroundColor: "var(--brand-soft)", borderColor: "var(--border)" }}
            >
              <span className="tabular font-medium" style={{ color: "var(--brand)" }}>
                {cartCount} item(s) · {formatINR(cartSubtotal)}
              </span>
              <Link
                href="/cart"
                className="font-semibold underline"
                style={{ color: "var(--brand)" }}
              >
                View Cart
              </Link>
            </div>
          )}

          <form
            onSubmit={handleSubmit}
            className="flex gap-2 border-t p-2.5"
            style={{ borderColor: "var(--border)" }}
          >
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask Genie for food or dishes..."
              disabled={sending}
              className="flex-1 rounded-xl border px-3 py-2 text-xs"
              style={{ backgroundColor: "var(--surface-muted)", borderColor: "var(--border)" }}
            />
            <button
              type="submit"
              disabled={sending || !input.trim()}
              className="rounded-xl px-3.5 py-2 text-xs font-semibold text-white disabled:opacity-50"
              style={{ backgroundColor: "var(--brand)" }}
            >
              Send
            </button>
          </form>
        </section>
      )}

      <button
        type="button"
        aria-label={open ? "Close Twiggy Genie" : "Open Twiggy Genie AI Assistant"}
        onClick={() =>
          setOpen((prev) => {
            const next = !prev;
            if (next) setUnreadCount(0);
            return next;
          })
        }
        className="relative flex items-center gap-2 rounded-full px-4 py-3 text-sm font-semibold text-white shadow-xl transition hover:scale-105"
        style={{ backgroundColor: "var(--brand)" }}
      >
        <span
          className="inline-flex h-6 w-6 items-center justify-center rounded-full text-xs font-bold"
          style={{ backgroundColor: "var(--amber)", color: "#18181b" }}
        >
          ✦
        </span>
        <span>{open ? "Close Genie" : "Genie AI"}</span>
        {!open && unreadCount > 0 && (
          <span
            aria-label={`${unreadCount} unread order updates`}
            className="absolute -right-1 -top-1 inline-flex min-w-[22px] items-center justify-center rounded-full bg-emerald-600 px-1.5 py-0.5 text-[10px] font-extrabold text-white shadow-md ring-2 ring-white"
          >
            +{unreadCount}
          </span>
        )}
      </button>
    </div>
  );
}
