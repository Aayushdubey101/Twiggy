"use client";

import Link from "next/link";
import { FormEvent, Fragment, useEffect, useRef, useState } from "react";
import { GenieCardsList } from "@/components/genie/genie-cards";
import { useGenieChat } from "@/components/genie/genie-chat-provider";
import { API_BASE_URL, formatINR, getStoredToken } from "@/lib/api-client";

const QUICK_PROMPTS = [
  "Find top pure veg restaurants here",
  "Suggest a Jain thali under ₹400",
  "Show my cart",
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

export default function GeniePage() {
  const {
    messages,
    sessionOrders,
    cartCount,
    cartSubtotal,
    cartQtyMap,
    loading,
    error,
    setError,
    sendMessage,
    quickAddDish,
    updateDishQty,
    confirmOrder,
    refreshPreviewCard,
    resetChat,
    clearUnread,
  } = useGenieChat();

  const [input, setInput] = useState("");
  const [recording, setRecording] = useState(false);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    clearUnread();
  }, [clearUnread]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, loading]);

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    const trimmed = input.trim();
    if (!trimmed || loading) return;
    setInput("");
    void sendMessage(trimmed);
  }

  async function toggleVoiceRecording() {
    if (recording && mediaRecorderRef.current) {
      mediaRecorderRef.current.stop();
      setRecording(false);
      return;
    }
    setError("");
    if (typeof navigator === "undefined" || !navigator.mediaDevices?.getUserMedia) {
      setError("Microphone is not supported in this browser.");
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
          if (!res.ok) {
            const payload = (await res.json().catch(() => null)) as {
              error?: { message?: string };
            } | null;
            setError(payload?.error?.message || "Voice transcription failed.");
            return;
          }
          const data = (await res.json()) as { transcript?: string };
          if (data.transcript?.trim()) {
            void sendMessage(data.transcript.trim());
          }
        } catch {
          setError("Could not reach voice transcription service.");
        }
      };
      mediaRecorderRef.current = recorder;
      recorder.start();
      setRecording(true);
    } catch {
      setError("Microphone permission denied.");
    }
  }

  async function speakText(text: string) {
    const clean = text.replace(/\*\*/g, "").slice(0, 450);
    const token = getStoredToken();
    try {
      const res = await fetch(`${API_BASE_URL}/api/v1/voice/speak`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        body: JSON.stringify({ text: clean }),
      });
      if (!res.ok) return;
      const data = (await res.json()) as { audio_base64?: string; mime_type?: string };
      if (!data.audio_base64) return;
      const audio = new Audio(`data:${data.mime_type || "audio/wav"};base64,${data.audio_base64}`);
      await audio.play();
    } catch {
      // Optional TTS fail-open.
    }
  }

  return (
    <div className="mx-auto flex h-[calc(100vh-140px)] min-h-[540px] max-w-4xl flex-col overflow-hidden rounded-3xl border shadow-sm" style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}>
      <div className="flex flex-wrap items-center justify-between gap-2 border-b px-5 py-3.5" style={{ borderColor: "var(--border)" }}>
        <div className="flex items-center gap-2.5">
          <span
            className="inline-flex h-8 w-8 items-center justify-center rounded-full text-sm font-bold text-white"
            style={{ backgroundColor: "var(--brand)" }}
          >
            ✦
          </span>
          <div>
            <h1 className="text-sm font-extrabold leading-tight">Twiggy Genie</h1>
            <p className="text-[11px]" style={{ color: "var(--text-muted)" }}>
              {loading ? "Working in background..." : "AI Ordering Assistant"}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <Link
            href="/cart"
            className="rounded-lg border px-2.5 py-1 text-[11px] font-bold transition hover:border-[var(--brand)] hover:text-[var(--brand)]"
            style={{ borderColor: "var(--border)" }}
          >
            🛒 {cartCount} {cartCount > 0 ? `· ${formatINR(cartSubtotal)}` : ""}
          </Link>
          {sessionOrders.length > 0 && (
            <Link
              href="/orders"
              className="rounded-lg border px-2.5 py-1 text-[11px] font-bold"
              style={{ borderColor: "#1BA672", color: "#1BA672" }}
            >
              📦 {sessionOrders.length}
            </Link>
          )}
          <button
            type="button"
            onClick={resetChat}
            className="rounded-lg border px-2.5 py-1 text-[11px] font-medium transition hover:border-[var(--brand)] hover:text-[var(--brand)]"
            style={{ borderColor: "var(--border)", color: "var(--text-muted)" }}
          >
            New Chat
          </button>
          <Link
            href="/"
            className="rounded-lg border px-2.5 py-1 text-[11px] font-medium transition hover:border-[var(--brand)] hover:text-[var(--brand)]"
            style={{ borderColor: "var(--border)", color: "var(--text-muted)" }}
          >
            Browse Menu
          </Link>
        </div>
      </div>

      <div className="flex-1 space-y-5 overflow-y-auto px-5 py-6">
        {messages.map((msg) => (
          <div
            key={msg.id}
            className={`flex flex-col gap-2 ${msg.role === "user" ? "items-end" : "items-start"}`}
          >
            <div
              className={`max-w-[82%] whitespace-pre-wrap px-4 py-2.5 text-sm leading-relaxed ${
                msg.role === "user" ? "rounded-2xl rounded-br-sm" : "rounded-2xl rounded-bl-sm"
              }`}
              style={{
                backgroundColor: msg.role === "user" ? "var(--brand)" : "var(--surface-muted)",
                color: msg.role === "user" ? "#ffffff" : "var(--text)",
              }}
            >
              {renderFormattedText(msg.text)}
            </div>

            {msg.role === "assistant" && msg.id !== "welcome" && (
              <div className="flex flex-wrap items-center gap-2 text-[11px]" style={{ color: "var(--text-muted)" }}>
                <button
                  type="button"
                  onClick={() => void speakText(msg.text)}
                  className="rounded-full border px-2 py-0.5 transition hover:border-[var(--brand)] hover:text-[var(--brand)]"
                  style={{ borderColor: "var(--border)" }}
                  title="Read aloud"
                >
                  🔊 Listen
                </button>
                {msg.toolTrace && msg.toolTrace.length > 0 && (
                  <details className="rounded-lg border px-2.5 py-0.5 transition hover:border-[var(--brand)]" style={{ borderColor: "var(--border)" }}>
                    <summary className="cursor-pointer select-none font-medium">
                      Tool calls ({msg.toolTrace.length})
                    </summary>
                    <ul className="mt-1.5 space-y-1 border-t pt-1 font-mono text-[10px]" style={{ borderColor: "var(--border)" }}>
                      {msg.toolTrace.map((t, idx) => (
                        <li key={idx} className="flex flex-wrap items-center gap-1">
                          <span>{t.status === "ok" || t.status === "success" ? "✓" : "⚠"}</span>
                          <span className="font-semibold">{t.tool_name}</span>
                          {t.summary ? (
                            <span className="font-sans" style={{ color: "var(--text-muted)" }}>
                              : {t.summary}
                            </span>
                          ) : null}
                        </li>
                      ))}
                    </ul>
                  </details>
                )}
              </div>
            )}

            {msg.cards && msg.cards.length > 0 && (
              <div className="w-full max-w-[92%]">
                <GenieCardsList
                  messageId={msg.id}
                  cards={msg.cards}
                  cartQtyMap={cartQtyMap}
                  onQuickAdd={(mid, dishName) => void quickAddDish(mid, dishName)}
                  onUpdateQty={(mid, nextQty) => void updateDishQty(mid, nextQty)}
                  onConfirmOrder={(confId, override, pm) => confirmOrder(confId, override, pm)}
                  onRefreshPreview={(oldConfId) => refreshPreviewCard(oldConfId)}
                />
              </div>
            )}
          </div>
        ))}

        {loading && (
          <div
            className="inline-flex items-center gap-2 rounded-2xl px-4 py-2.5 text-xs"
            style={{ backgroundColor: "var(--surface-muted)", color: "var(--text-muted)" }}
          >
            <span className="h-2 w-2 animate-pulse rounded-full" style={{ backgroundColor: "var(--brand)" }} />
            Thinking... (safe to minimize or switch pages)
          </div>
        )}
        <div ref={messagesEndRef} />
      </div>

      {error && (
        <div
          className="mx-5 mb-2 rounded-xl px-3.5 py-2 text-xs"
          style={{ backgroundColor: "var(--danger-soft)", color: "var(--danger)" }}
        >
          {error}
        </div>
      )}

      <div className="border-t px-4 py-3.5" style={{ borderColor: "var(--border)", backgroundColor: "var(--surface)" }}>
        <div className="mb-2.5 flex flex-wrap gap-1.5">
          {QUICK_PROMPTS.map((chip) => (
            <button
              key={chip}
              type="button"
              onClick={() => void sendMessage(chip)}
              disabled={loading}
              className="rounded-full border px-3 py-1 text-[11px] font-medium transition hover:border-[var(--brand)] hover:text-[var(--brand)] disabled:opacity-50"
              style={{ borderColor: "var(--border)", backgroundColor: "var(--bg)", color: "var(--text-muted)" }}
            >
              {chip}
            </button>
          ))}
        </div>

        <form onSubmit={handleSubmit} className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => void toggleVoiceRecording()}
            aria-label={recording ? "Stop voice recording" : "Start voice recording"}
            title={recording ? "Stop recording" : "Speak to Genie"}
            className={`inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-full border transition hover:border-[var(--brand)] hover:text-[var(--brand)] ${
              recording ? "animate-pulse text-white" : ""
            }`}
            style={{
              backgroundColor: recording ? "var(--danger)" : "var(--bg)",
              borderColor: recording ? "var(--danger)" : "var(--border)",
              color: recording ? "#ffffff" : "var(--text)",
            }}
          >
            {recording ? (
              <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
                <rect x="6" y="6" width="12" height="12" rx="2.5" />
              </svg>
            ) : (
              <svg
                width="18"
                height="18"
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
            placeholder="Ask Genie what you're craving, allergies, or budget..."
            className="h-11 flex-1 rounded-full border px-4 text-sm focus:outline-none"
            style={{ backgroundColor: "var(--bg)", borderColor: "var(--border)" }}
          />
          <button
            type="submit"
            disabled={loading || !input.trim()}
            className="h-11 shrink-0 rounded-full px-5 text-sm font-bold text-white transition hover:opacity-95 disabled:opacity-50"
            style={{ backgroundColor: "var(--brand)" }}
          >
            Send
          </button>
        </form>
      </div>
    </div>
  );
}
