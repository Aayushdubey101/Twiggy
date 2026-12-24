"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { apiRequest, getStoredToken } from "@/lib/api-client";
import { notifyCartUpdated } from "@/lib/events";
import {
  clearGenieSession,
  loadGenieSession,
  saveGenieSession,
} from "@/lib/genie-session";
import { streamGenieChat } from "@/lib/genie-stream";
import type { GenieCard, ToolTraceItem } from "@/types/restaurant.types";

export interface GenieMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  toolTrace?: ToolTraceItem[];
  cards?: GenieCard[];
  grounded?: boolean;
}

export interface DeliveryOverride {
  delivery_address?: string;
  delivery_city?: string;
}

interface CartLite {
  item_count: number;
  subtotal_paise: number;
  items?: Array<{ menu_item_id: string; quantity: number }>;
}

interface UserProfileLite {
  full_name: string;
  city: string;
  diet?: string;
}

interface GenieChatContextValue {
  messages: GenieMessage[];
  conversationId?: string;
  sessionOrders: { id: string; status: string }[];
  cartCount: number;
  cartSubtotal: number;
  cartQtyMap: Record<string, number>;
  loading: boolean;
  error: string;
  unreadCount: number;
  setError: (msg: string) => void;
  clearUnread: () => void;
  sendMessage: (text: string) => Promise<void>;
  quickAddDish: (menuItemId: string, dishName: string) => Promise<void>;
  updateDishQty: (menuItemId: string, nextQty: number) => Promise<void>;
  confirmOrder: (
    confirmationId: string,
    deliveryOverride?: DeliveryOverride,
    paymentMethod?: "cod" | "online",
  ) => Promise<Record<string, unknown> | null>;
  refreshPreviewCard: (oldConfirmationId: string) => Promise<void>;
  resetChat: () => void;
  refreshCart: () => Promise<void>;
}

const DEFAULT_WELCOME: GenieMessage = {
  id: "welcome",
  role: "assistant",
  text: "Namaste! Ask me to discover restaurants, check safe menus, manage your cart, or preview an order.",
};

const GenieChatContext = createContext<GenieChatContextValue | null>(null);

export function GenieChatProvider({ children }: { children: ReactNode }) {
  const [messages, setMessages] = useState<GenieMessage[]>([DEFAULT_WELCOME]);
  const [conversationId, setConversationId] = useState<string | undefined>();
  const [sessionOrders, setSessionOrders] = useState<{ id: string; status: string }[]>([]);
  const [cartCount, setCartCount] = useState(0);
  const [cartSubtotal, setCartSubtotal] = useState(0);
  const [cartQtyMap, setCartQtyMap] = useState<Record<string, number>>({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [unreadCount, setUnreadCount] = useState(0);

  const hydratedRef = useRef(false);
  const ordersSeededRef = useRef(false);
  const orderStatusMapRef = useRef<Record<string, string>>({});
  const onlinePaidOrderIdsRef = useRef<Set<string>>(new Set());
  const inFlightRef = useRef(false);

  const applyCart = useCallback((cart: CartLite | null) => {
    if (!cart) {
      setCartCount(0);
      setCartSubtotal(0);
      setCartQtyMap({});
      return;
    }
    setCartCount(cart.item_count ?? 0);
    setCartSubtotal(cart.subtotal_paise ?? 0);
    const map: Record<string, number> = {};
    for (const item of cart.items ?? []) {
      map[item.menu_item_id] = item.quantity;
    }
    setCartQtyMap(map);
  }, []);

  const refreshCart = useCallback(async () => {
    if (!getStoredToken()) {
      applyCart(null);
      return;
    }
    try {
      const cart = await apiRequest<CartLite>("/api/v1/cart");
      applyCart(cart);
    } catch {
      // Leave existing cart state intact on transient errors.
    }
  }, [applyCart]);

  const hydrateForUser = useCallback(() => {
    const saved = loadGenieSession();
    if (saved.messages.length > 0) {
      setMessages(saved.messages);
      setConversationId(saved.conversationId);
      setSessionOrders(saved.sessionOrders);
    } else {
      setMessages([DEFAULT_WELCOME]);
      setConversationId(undefined);
      setSessionOrders([]);
      orderStatusMapRef.current = {};
      ordersSeededRef.current = false;
    }
    void refreshCart();
  }, [refreshCart]);

  useEffect(() => {
    hydrateForUser();
    hydratedRef.current = true;
    const onAuth = () => hydrateForUser();
    const onCart = () => void refreshCart();
    window.addEventListener("twiggy:auth-updated", onAuth);
    window.addEventListener("twiggy:cart-updated", onCart);
    return () => {
      window.removeEventListener("twiggy:auth-updated", onAuth);
      window.removeEventListener("twiggy:cart-updated", onCart);
    };
  }, [hydrateForUser, refreshCart]);

  useEffect(() => {
    if (!hydratedRef.current) return;
    if (messages.length === 0 || (messages.length === 1 && messages[0].id === "welcome")) {
      return;
    }
    saveGenieSession({ conversationId, messages, sessionOrders }, "genie-provider");
  }, [conversationId, messages, sessionOrders]);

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
        // Keep static greeting when unauthenticated or unreachable.
      });
    return () => {
      cancelled = true;
    };
  }, []);

  // Background live order watcher (single global poller instead of duplicated timers)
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
          "/api/v1/orders?limit=10",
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
            updates.push(ord);
          }
        }
        if (updates.length > 0) {
          setMessages((prev) => {
            const existingIds = new Set(prev.map((m) => m.id));
            const nextMsgs = updates
              .map((ord) => {
                const msgId = `live-${String(ord.id)}-${String(ord.status)}`;
                if (existingIds.has(msgId)) return null;
                if (
                  String(ord.status ?? "").toUpperCase() === "PLACED" &&
                  onlinePaidOrderIdsRef.current.has(String(ord.id ?? ""))
                ) {
                  return null;
                }
                const prettyStatus = String(ord.status ?? "").replaceAll("_", " ");
                const restName = String(ord.restaurant_name ?? "your restaurant");
                const mode = onlinePaidOrderIdsRef.current.has(String(ord.id ?? ""))
                  ? "online"
                  : "cod";
                return {
                  id: msgId,
                  role: "assistant" as const,
                  text: `Live order update: Your order at **${restName}** is now **${prettyStatus}**.`,
                  cards: [{ card_type: "order_status" as const, data: { ...ord, payment_mode: mode } }],
                };
              })
              .filter((m): m is NonNullable<typeof m> => m !== null);
            return nextMsgs.length > 0 ? [...prev, ...nextMsgs] : prev;
          });
          setUnreadCount((c) => c + updates.length);
        }
      } catch {
        // Silent fail-open during background polling
      }
    }
    void pollOrders();
    const timer = window.setInterval(() => void pollOrders(), 4000);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, []);

  const sendMessage = useCallback(
    async (text: string) => {
      const trimmed = text.trim();
      if (!trimmed || inFlightRef.current) return;
      inFlightRef.current = true;
      setError("");
      setLoading(true);
      setMessages((prev) => {
        const last = prev[prev.length - 1];
        if (last && last.role === "user" && last.text === trimmed) return prev;
        return [...prev, { id: `u-${Date.now()}`, role: "user", text: trimmed }];
      });

      const assistantId = `a-${Date.now()}`;
      let inserted = false;
      const ensureMsg = () => {
        if (inserted) return;
        inserted = true;
        setMessages((prev) => [
          ...prev,
          { id: assistantId, role: "assistant", text: "", toolTrace: [], cards: [], grounded: true },
        ]);
      };

      try {
        await streamGenieChat(trimmed, conversationId, {
          onTool: (trace) => {
            ensureMsg();
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantId ? { ...m, toolTrace: [...(m.toolTrace ?? []), trace] } : m,
              ),
            );
          },
          onDelta: (chunk) => {
            ensureMsg();
            setMessages((prev) =>
              prev.map((m) => (m.id === assistantId ? { ...m, text: m.text + chunk } : m)),
            );
          },
          onDone: (meta) => {
            ensureMsg();
            setConversationId(meta.conversation_id);
            setCartCount(meta.cart_item_count);
            setCartSubtotal(meta.cart_subtotal_paise);
            notifyCartUpdated();
            void refreshCart();
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantId
                  ? { ...m, cards: meta.cards ?? [], grounded: meta.grounded ?? true }
                  : m,
              ),
            );
            setUnreadCount((c) => c + 1);
          },
        });
      } catch (err) {
        const errMsg =
          err instanceof Error ? err.message : "Could not reach Genie. Please sign in first.";
        setError(errMsg);
        setMessages((prev) => [
          ...prev,
          {
            id: `err-${Date.now()}`,
            role: "assistant",
            text: `Sorry, I couldn't complete that right now (${errMsg}). Please try again.`,
          },
        ]);
      } finally {
        inFlightRef.current = false;
        setLoading(false);
      }
    },
    [conversationId, refreshCart],
  );

  const markPreviewsStale = useCallback(() => {
    setMessages((prev) =>
      prev.map((m) =>
        m.cards && m.cards.some((c) => c.card_type === "order_preview" && !c.data.placed)
          ? {
              ...m,
              cards: m.cards.map((c) =>
                c.card_type === "order_preview" && !c.data.placed
                  ? { ...c, data: { ...c.data, stale: true } }
                  : c,
              ),
            }
          : m,
      ),
    );
  }, []);

  const refreshPreviewCard = useCallback(async (oldConfirmationId: string) => {
    setError("");
    try {
      const preview = await apiRequest<Record<string, unknown>>("/api/v1/orders/preview", {
        method: "POST",
      });
      setMessages((prev) =>
        prev.map((m) =>
          m.cards && m.cards.length > 0
            ? {
                ...m,
                cards: m.cards.map((c) =>
                  c.card_type === "order_preview" &&
                  String(c.data.confirmation_id ?? "") === oldConfirmationId
                    ? {
                        ...c,
                        data: {
                          ...preview,
                          default_payment_mode: c.data.default_payment_mode ?? "online",
                          stale: false,
                          placed: false,
                        },
                      }
                    : c,
                ),
              }
            : m,
        ),
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not refresh order preview.");
    }
  }, []);

  const quickAddDish = useCallback(
    async (menuItemId: string, _dishName: string) => {
      setError("");
      try {
        const cart = await apiRequest<CartLite>("/api/v1/cart/items", {
          method: "POST",
          body: JSON.stringify({ menu_item_id: menuItemId, quantity: 1 }),
        });
        applyCart(cart);
        markPreviewsStale();
        notifyCartUpdated();
      } catch (err) {
        setError(err instanceof Error ? err.message : "Could not add dish to cart");
      }
    },
    [applyCart, markPreviewsStale],
  );

  const updateDishQty = useCallback(
    async (menuItemId: string, nextQty: number) => {
      setError("");
      try {
        const cart =
          nextQty <= 0
            ? await apiRequest<CartLite>(`/api/v1/cart/items/${menuItemId}`, {
                method: "DELETE",
              })
            : await apiRequest<CartLite>(`/api/v1/cart/items/${menuItemId}`, {
                method: "PATCH",
                body: JSON.stringify({ quantity: nextQty }),
              });
        applyCart(cart);
        markPreviewsStale();
        notifyCartUpdated();
      } catch (err) {
        setError(err instanceof Error ? err.message : "Could not update quantity");
      }
    },
    [applyCart, markPreviewsStale],
  );

  const confirmOrder = useCallback(
    async (
      confirmationId: string,
      deliveryOverride?: DeliveryOverride,
      paymentMethod: "cod" | "online" = "cod",
    ) => {
      setError("");
      try {
        const payload: Record<string, unknown> = { confirmation_id: confirmationId };
        if (deliveryOverride?.delivery_address?.trim()) {
          payload.delivery_address = deliveryOverride.delivery_address.trim();
        }
        if (deliveryOverride?.delivery_city?.trim()) {
          payload.delivery_city = deliveryOverride.delivery_city.trim();
        }
        const order = await apiRequest<Record<string, unknown>>("/api/v1/orders", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        const oid = String(order.id ?? "");
        const oStatus = String(order.status ?? "PLACED").toUpperCase();
        const siblingIds = Array.isArray(order.sibling_order_ids)
          ? order.sibling_order_ids.map(String).filter(Boolean)
          : oid
            ? [oid]
            : [];
        if (paymentMethod === "online") {
          for (const sid of siblingIds) {
            onlinePaidOrderIdsRef.current.add(sid);
          }
        }
        if (siblingIds.length > 0) {
          for (const sid of siblingIds) {
            orderStatusMapRef.current[sid] = oStatus;
          }
          ordersSeededRef.current = true;
          setSessionOrders((prev) => {
            const existing = new Set(prev.map((x) => x.id));
            const additions = siblingIds
              .filter((sid) => !existing.has(sid))
              .map((sid) => ({ id: sid, status: oStatus }));
            return additions.length > 0 ? [...prev, ...additions] : prev;
          });
        }
        applyCart(null);
        notifyCartUpdated();
        const paymentLabel =
          paymentMethod === "online"
            ? "Online (UPI / QR) — Payment simulated & confirmed."
            : "Cash on Delivery.";
        setMessages((prev) => [
          ...prev.map((m) =>
            m.cards && m.cards.length > 0
              ? {
                  ...m,
                  cards: m.cards.map((c) =>
                    c.card_type === "order_preview" &&
                    String(c.data.confirmation_id ?? "") === confirmationId
                      ? { ...c, data: { ...c.data, placed: true } }
                      : c,
                  ),
                }
              : m,
          ),
          {
            id: `ord-${Date.now()}`,
            role: "assistant",
            text: `Your order has been placed safely! Payment method: ${paymentLabel}`,
            cards: [
              {
                card_type: "order_status",
                data: { ...order, payment_mode: paymentMethod },
              },
            ],
          },
        ]);
        return order;
      } catch (err) {
        setError(err instanceof Error ? err.message : "Order confirmation failed");
        return null;
      }
    },
    [applyCart],
  );

  const resetChat = useCallback(() => {
    clearGenieSession("genie-provider");
    setConversationId(undefined);
    setSessionOrders([]);
    setUnreadCount(0);
    setError("");
    setMessages([DEFAULT_WELCOME]);
  }, []);

  return (
    <GenieChatContext.Provider
      value={{
        messages,
        conversationId,
        sessionOrders,
        cartCount,
        cartSubtotal,
        cartQtyMap,
        loading,
        error,
        unreadCount,
        setError,
        clearUnread: () => setUnreadCount(0),
        sendMessage,
        quickAddDish,
        updateDishQty,
        confirmOrder,
        refreshPreviewCard,
        resetChat,
        refreshCart,
      }}
    >
      {children}
    </GenieChatContext.Provider>
  );
}

export function useGenieChat(): GenieChatContextValue {
  const ctx = useContext(GenieChatContext);
  if (!ctx) {
    throw new Error("useGenieChat must be used within GenieChatProvider");
  }
  return ctx;
}
