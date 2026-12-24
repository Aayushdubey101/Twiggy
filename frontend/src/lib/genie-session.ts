"use client";

import { getTokenUserId } from "@/lib/api-client";
import type { GenieCard, ToolTraceItem } from "@/types/restaurant.types";

export interface SyncedGenieMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  toolTrace?: ToolTraceItem[];
  cards?: GenieCard[];
  grounded?: boolean;
}

export interface SyncedSessionOrder {
  id: string;
  status: string;
}

export interface GenieSessionState {
  conversationId?: string;
  messages: SyncedGenieMessage[];
  sessionOrders: SyncedSessionOrder[];
}

interface SyncEventPayload {
  sourceId: string;
  userId: string | null;
  state: GenieSessionState;
}

const LEGACY_STORAGE_KEY = "twiggy:genie-session:v1";
const STORAGE_PREFIX = "twiggy:genie-session:v2:";
const SYNC_EVENT = "twiggy:genie-sync";
let lastSerialized = "";

function getUserStorageKey(explicitUserId?: string | null): string | null {
  const userId = explicitUserId !== undefined ? explicitUserId : getTokenUserId();
  if (!userId) return null;
  return `${STORAGE_PREFIX}${userId}`;
}

export function purgeLegacyGenieSession(): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.removeItem(LEGACY_STORAGE_KEY);
  } catch {
    // Ignore storage errors cleanly.
  }
}

export function loadGenieSession(): GenieSessionState {
  if (typeof window === "undefined") {
    return { messages: [], sessionOrders: [] };
  }
  purgeLegacyGenieSession();
  const key = getUserStorageKey();
  if (!key) {
    lastSerialized = "";
    return { messages: [], sessionOrders: [] };
  }
  try {
    const raw = window.localStorage.getItem(key);
    if (!raw) {
      lastSerialized = "";
      return { messages: [], sessionOrders: [] };
    }
    lastSerialized = raw;
    const parsed = JSON.parse(raw) as Partial<GenieSessionState>;
    return {
      conversationId: typeof parsed.conversationId === "string" ? parsed.conversationId : undefined,
      messages: Array.isArray(parsed.messages) ? parsed.messages.slice(-60) : [],
      sessionOrders: Array.isArray(parsed.sessionOrders) ? parsed.sessionOrders : [],
    };
  } catch {
    return { messages: [], sessionOrders: [] };
  }
}

export function saveGenieSession(state: GenieSessionState, sourceId: string): void {
  if (typeof window === "undefined") return;
  const userId = getTokenUserId();
  const key = getUserStorageKey(userId);
  if (!key) return;
  try {
    const safe: GenieSessionState = {
      conversationId: state.conversationId,
      messages: state.messages.slice(-60),
      sessionOrders: state.sessionOrders.slice(-20),
    };
    const serialized = JSON.stringify(safe);
    // Dedupe identical writes so two mounted views can never ping-pong endlessly.
    if (serialized === lastSerialized) return;
    lastSerialized = serialized;
    window.localStorage.setItem(key, serialized);
    const detail: SyncEventPayload = { sourceId, userId, state: safe };
    window.dispatchEvent(new CustomEvent(SYNC_EVENT, { detail }));
  } catch {
    // Ignore storage quota errors cleanly.
  }
}

export function clearGenieSession(sourceId: string, explicitUserId?: string | null): void {
  if (typeof window === "undefined") return;
  try {
    lastSerialized = "";
    purgeLegacyGenieSession();
    const userId = explicitUserId !== undefined ? explicitUserId : getTokenUserId();
    const key = getUserStorageKey(userId);
    if (key) {
      window.localStorage.removeItem(key);
    }
    const detail: SyncEventPayload = {
      sourceId,
      userId: userId ?? null,
      state: { messages: [], sessionOrders: [] },
    };
    window.dispatchEvent(new CustomEvent(SYNC_EVENT, { detail }));
  } catch {
    // Ignore storage errors cleanly.
  }
}

export function subscribeGenieSession(
  ignoreSourceId: string,
  handler: (state: GenieSessionState) => void,
): () => void {
  if (typeof window === "undefined") return () => {};
  const listener = (ev: Event) => {
    const ce = ev as CustomEvent<SyncEventPayload>;
    if (!ce.detail || ce.detail.sourceId === ignoreSourceId) return;
    const currentUserId = getTokenUserId();
    if (ce.detail.userId !== currentUserId) {
      handler({ messages: [], sessionOrders: [] });
      return;
    }
    handler(ce.detail.state);
  };
  const storageListener = (ev: StorageEvent) => {
    const activeKey = getUserStorageKey();
    if (ev.key === activeKey || ev.key === LEGACY_STORAGE_KEY) {
      handler(loadGenieSession());
    }
  };
  window.addEventListener(SYNC_EVENT, listener);
  window.addEventListener("storage", storageListener);
  return () => {
    window.removeEventListener(SYNC_EVENT, listener);
    window.removeEventListener("storage", storageListener);
  };
}
