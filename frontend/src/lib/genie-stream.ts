import { API_BASE_URL, getStoredToken } from "@/lib/api-client";
import type { GenieCard, ToolTraceItem } from "@/types/restaurant.types";

export interface GenieStreamDoneMeta {
  conversation_id: string;
  cart_item_count: number;
  cart_subtotal_paise: number;
  cards: GenieCard[];
  grounded: boolean;
}

export interface StreamGenieCallbacks {
  onTool?: (trace: ToolTraceItem) => void;
  onDelta?: (chunk: string) => void;
  onDone?: (meta: GenieStreamDoneMeta) => void;
}

export async function streamGenieChat(
  message: string,
  conversationId: string | null | undefined,
  callbacks: StreamGenieCallbacks,
): Promise<void> {
  const token = getStoredToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    Accept: "text/event-stream",
  };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const response = await fetch(`${API_BASE_URL}/api/v1/genie/chat/stream`, {
    method: "POST",
    headers,
    body: JSON.stringify({
      message,
      conversation_id: conversationId ?? null,
    }),
  });

  if (!response.ok || !response.body) {
    let errMsg = `Failed to reach Genie (${response.status})`;
    try {
      const payload = (await response.json()) as { error?: { message?: string } };
      if (payload?.error?.message) errMsg = payload.error.message;
    } catch {
      // Keep default HTTP status message.
    }
    throw new Error(errMsg);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  const processBlock = (block: string) => {
    let eventName = "message";
    const dataLines: string[] = [];
    for (const line of block.split(/\r?\n/)) {
      if (line.startsWith("event:")) {
        eventName = line.slice(6).trim();
      } else if (line.startsWith("data:")) {
        dataLines.push(line.slice(5).trim());
      }
    }
    if (dataLines.length === 0) return;
    const rawData = dataLines.join("\n");
    try {
      const parsed = JSON.parse(rawData) as Record<string, unknown>;
      if (eventName === "tool") {
        callbacks.onTool?.(parsed as unknown as ToolTraceItem);
      } else if (eventName === "delta") {
        const text = typeof parsed.text === "string" ? parsed.text : "";
        if (text) callbacks.onDelta?.(text);
      } else if (eventName === "done") {
        callbacks.onDone?.(parsed as unknown as GenieStreamDoneMeta);
      }
    } catch {
      // Ignore malformed SSE chunks safely.
    }
  };

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const blocks = buffer.split(/\r?\n\r?\n/);
    buffer = blocks.pop() ?? "";
    for (const block of blocks) {
      if (block.trim()) processBlock(block);
    }
  }
  if (buffer.trim()) {
    processBlock(buffer);
  }
}
