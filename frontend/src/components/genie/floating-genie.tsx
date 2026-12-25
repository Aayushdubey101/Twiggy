"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { FormEvent, Fragment, useEffect, useRef, useState } from "react";
import { GenieCardsList } from "@/components/genie/genie-cards";
import { useGenieChat } from "@/components/genie/genie-chat-provider";
import { API_BASE_URL, getStoredToken } from "@/lib/api-client";

const QUICK_PROMPTS = [
  "Pure veg under ₹300",
  "Best rated here",
  "Preview my order",
];

function renderFormattedText(text: string) {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
  return parts.map((part, idx) => {
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return <strong key={idx}>{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith("`") && part.endsWith("`") && part.length > 2) {
      return (
        <span key={idx} className="rounded bg-black/5 px-1 py-0.5 font-mono text-[0.9em]">
          {part.slice(1, -1)}
        </span>
      );
    }
    return <Fragment key={idx}>{part}</Fragment>;
  });
}

export function FloatingGenie() {
  const pathname = usePathname();
  const {
    messages,
    sessionOrders,
    cartCount,
    cartQtyMap,
    loading,
    error,
    unreadCount,
    clearUnread,
    sendMessage,
    quickAddDish,
    updateDishQty,
    confirmOrder,
    refreshPreviewCard,
    resetChat,
  } = useGenieChat();

  const [open, setOpen] = useState(false);
  const [input, setInput] = useState("");
  const [recording, setRecording] = useState(false);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);
  const scrollRef = useRef<HTMLDivElement>(null);

  async function toggleVoiceRecording() {
    if (recording && mediaRecorderRef.current) {
      mediaRecorderRef.current.stop();
      setRecording(false);
      return;
    }
    if (typeof navigator === "undefined" || !navigator.mediaDevices?.getUserMedia) {
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const recorder = new MediaRecorder(stream);
      audioChunksRef.current = [];
      recorder.ondataavailable = (ev) => {
        if (ev.data.size > 0) audioChunksRef.current.push(ev.data);
      };
      recorder.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        const blob = new Blob(audioChunksRef.current, { type: "audio/webm" });
        const formData = new FormData();
        formData.append("file", blob, "voice.webm");
        const token = getStoredToken();
        try {
          const res = await fetch(`${API_BASE_URL}/api/v1/voice/transcribe`, {
            method: "POST",
            headers: token ? { Authorization: `Bearer ${token}` } : undefined,
            body: formData,
          });
          if (!res.ok) return;
          const data = (await res.json()) as { transcript?: string };
          if (data.transcript?.trim()) {
            void sendMessage(data.transcript.trim());
          }
        } catch {
          // Silent fail-open in compact popup.
        }
      };
      mediaRecorderRef.current = recorder;
      recorder.start();
      setRecording(true);
    } catch {
      // Permission denied or unavailable.
    }
  }

  useEffect(() => {
    if (open) {
      clearUnread();
      scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
    }
  }, [open, messages, loading, clearUnread]);

  if (pathname === "/genie" || pathname === "/cart" || pathname === "/payment") {
    return null;
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    const trimmed = input.trim();
    if (!trimmed || loading) return;
    setInput("");
    void sendMessage(trimmed);
  }

  return (
    <div className="fixed bottom-[max(1rem,env(safe-area-inset-bottom))] right-4 z-50 flex flex-col items-end gap-3 sm:bottom-5 sm:right-5">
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
                ✦
              </span>
              <div>
                <h2 className="text-sm font-semibold leading-tight">Twiggy Genie</h2>
                <p className="text-[11px] text-white/80">
                  {loading ? "Thinking in background..." : "AI Ordering Assistant"}
                </p>
              </div>
            </div>
            <div className="flex items-center gap-1.5">
              <Link
                href="/cart"
                onClick={() => setOpen(false)}
                className="rounded-md bg-white/15 px-2 py-1 text-[11px] font-bold hover:bg-white/25"
                title="Open cart"
              >
                🛒 {cartCount}
              </Link>
              {sessionOrders.length > 0 && (
                <Link
                  href="/orders"
                  onClick={() => setOpen(false)}
                  className="rounded-md bg-white/15 px-2 py-1 text-[11px] font-bold hover:bg-white/25"
                  title="Track orders"
                >
                  📦 {sessionOrders.length}
                </Link>
              )}
              <Link
                href="/genie"
                onClick={() => setOpen(false)}
                className="rounded-md bg-white/15 px-2 py-1 text-[11px] font-medium hover:bg-white/25"
              >
                Expand
              </Link>
              <button
                type="button"
                onClick={resetChat}
                className="rounded-md bg-white/15 px-2 py-1 text-[11px] font-medium hover:bg-white/25"
                title="Start new chat"
              >
                New
              </button>
              <button
                type="button"
                aria-label="Minimize Genie popup"
                onClick={() => setOpen(false)}
                className="rounded-md bg-white/15 px-2 py-1 text-[11px] font-bold hover:bg-white/25"
              >
                ✕
              </button>
            </div>
          </div>

          <div ref={scrollRef} className="flex-1 space-y-3 overflow-y-auto p-3">
            {messages.map((msg) => (
              <div
                key={msg.id}
                className={`flex flex-col gap-1.5 ${msg.role === "user" ? "items-end" : "items-start"}`}
              >
                <div
                  className={`max-w-[88%] whitespace-pre-wrap rounded-2xl px-3 py-2 text-xs leading-relaxed ${
                    msg.role === "user" ? "rounded-br-sm" : "rounded-bl-sm"
                  }`}
                  style={{
                    backgroundColor: msg.role === "user" ? "var(--brand)" : "var(--surface-muted)",
                    color: msg.role === "user" ? "#ffffff" : "var(--text)",
                  }}
                >
                  {renderFormattedText(msg.text)}
                </div>
                {msg.cards && msg.cards.length > 0 && (
                  <GenieCardsList
                    messageId={msg.id}
                    cards={msg.cards}
                    cartQtyMap={cartQtyMap}
                    onQuickAdd={(mid, dishName) => void quickAddDish(mid, dishName)}
                    onUpdateQty={(mid, nextQty) => void updateDishQty(mid, nextQty)}
                    onConfirmOrder={(confId, override, pm) => confirmOrder(confId, override, pm)}
                    onRefreshPreview={(oldConfId) => refreshPreviewCard(oldConfId)}
                    onNavigate={() => setOpen(false)}
                  />
                )}
              </div>
            ))}
            {loading && (
              <div
                className="inline-flex items-center gap-2 rounded-xl px-3 py-2 text-xs"
                style={{ backgroundColor: "var(--surface-muted)", color: "var(--text-muted)" }}
              >
                <span className="h-2 w-2 animate-pulse rounded-full" style={{ backgroundColor: "var(--brand)" }} />
                Thinking... (safe to minimize)
              </div>
            )}
          </div>

          {error && (
            <div
              className="mx-3 mb-2 rounded-lg px-2.5 py-2 text-[11px]"
              style={{ backgroundColor: "var(--danger-soft)", color: "var(--danger)" }}
            >
              {error}{" "}
              {!getStoredToken() && (
                <Link href="/login" onClick={() => setOpen(false)} className="underline">
                  Sign in
                </Link>
              )}
            </div>
          )}

          <div className="border-t p-2.5" style={{ borderColor: "var(--border)" }}>
            <div className="mb-2 flex flex-wrap gap-1">
              {QUICK_PROMPTS.map((q) => (
                <button
                  key={q}
                  type="button"
                  disabled={loading}
                  onClick={() => void sendMessage(q)}
                  className="rounded-full border px-2.5 py-0.5 text-[10px] font-medium transition hover:border-[var(--brand)] hover:text-[var(--brand)] disabled:opacity-50"
                  style={{ borderColor: "var(--border)", color: "var(--text-muted)" }}
                >
                  {q}
                </button>
              ))}
            </div>
            <form onSubmit={handleSubmit} className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={() => void toggleVoiceRecording()}
                aria-label={recording ? "Stop voice recording" : "Start voice recording"}
                title={recording ? "Stop recording" : "Speak to Genie"}
                className={`inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full border transition hover:border-[var(--brand)] hover:text-[var(--brand)] ${
                  recording ? "animate-pulse text-white" : ""
                }`}
                style={{
                  backgroundColor: recording ? "var(--danger)" : "var(--bg)",
                  borderColor: recording ? "var(--danger)" : "var(--border)",
                  color: recording ? "#ffffff" : "var(--text)",
                }}
              >
                {recording ? (
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
                    <rect x="6" y="6" width="12" height="12" rx="2.5" />
                  </svg>
                ) : (
                  <svg
                    width="15"
                    height="15"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="2"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    aria-hidden="true"
                  >
                    <path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z" />
                    <path d="M19 10v2a7 7 0 0 1-14 0v-2" />
                    <line x1="12" x2="12" y1="19" y2="22" />
                  </svg>
                )}
              </button>
              <input
                type="text"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder="Ask Genie..."
                className="h-9 flex-1 rounded-full border px-3 text-xs focus:outline-none"
                style={{ borderColor: "var(--border)", backgroundColor: "var(--bg)" }}
              />
              <button
                type="submit"
                disabled={loading || !input.trim()}
                className="h-9 rounded-full px-3.5 text-xs font-bold text-white disabled:opacity-50"
                style={{ backgroundColor: "var(--brand)" }}
              >
                Send
              </button>
            </form>
          </div>
        </section>
      )}

      {!open && (
        <button
          type="button"
          onClick={() => setOpen(true)}
          className="relative flex items-center gap-2 rounded-full px-4 py-3 text-xs font-extrabold text-white shadow-lg transition hover:scale-[1.03]"
          style={{ backgroundColor: "var(--brand)" }}
        >
          <span>{loading ? "● Thinking..." : "✦ Genie AI"}</span>
          {unreadCount > 0 && (
            <span className="inline-flex h-5 min-w-[20px] items-center justify-center rounded-full bg-emerald-500 px-1 text-[10px] font-black text-white">
              +{unreadCount}
            </span>
          )}
        </button>
      )}
    </div>
  );
}
