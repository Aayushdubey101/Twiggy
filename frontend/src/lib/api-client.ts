export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

export const TOKEN_STORAGE_KEY = "twiggy_access_token";

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

export function formatINR(paise: number): string {
  return `₹${(paise / 100).toFixed(2)}`;
}

export function getStoredToken(): string | null {
  if (typeof window === "undefined") {
    return null;
  }
  return window.localStorage.getItem(TOKEN_STORAGE_KEY);
}

/**
 * Extract the JWT `sub` claim strictly for client-side storage scoping
 * (e.g., per-user Genie chat cache). Never used for authorization decisions.
 */
export function getTokenUserId(): string | null {
  const token = getStoredToken();
  if (!token) return null;
  try {
    const parts = token.split(".");
    if (parts.length < 2) return null;
    const base64 = parts[1].replace(/-/g, "+").replace(/_/g, "/");
    const padded = base64.padEnd(base64.length + ((4 - (base64.length % 4)) % 4), "=");
    const json = JSON.parse(atob(padded)) as { sub?: unknown; exp?: unknown };
    if (typeof json.exp === "number" && json.exp * 1000 < Date.now()) {
      return null;
    }
    return typeof json.sub === "string" && json.sub.trim() ? json.sub.trim() : null;
  } catch {
    return null;
  }
}

export function setStoredToken(token: string): void {
  if (typeof window !== "undefined") {
    window.localStorage.setItem(TOKEN_STORAGE_KEY, token);
  }
}

export function clearStoredToken(): void {
  if (typeof window !== "undefined") {
    window.localStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

let handlingUnauthorized = false;

function handleUnauthorized(): void {
  if (typeof window === "undefined" || handlingUnauthorized) return;
  handlingUnauthorized = true;
  try {
    const hadToken = Boolean(getStoredToken());
    clearStoredToken();
    // Always remove legacy global Genie cache so prior sessions never leak.
    window.localStorage.removeItem("twiggy:genie-session:v1");
    if (hadToken) {
      window.dispatchEvent(new CustomEvent("twiggy:auth-updated"));
      window.dispatchEvent(new CustomEvent("twiggy:cart-updated"));
    }
  } finally {
    setTimeout(() => {
      handlingUnauthorized = false;
    }, 500);
  }
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(options.headers);
  if (!headers.has("Content-Type") && options.body) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
  });

  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const payload = (await response.json()) as {
        error?: {
          message?: string;
          details?: { errors?: Array<{ loc?: unknown; msg?: string }> };
        };
        detail?: Array<{ loc?: unknown; msg?: string }> | string;
      };
      const fieldErrors =
        payload?.error?.details?.errors ??
        (Array.isArray(payload?.detail) ? payload.detail : undefined);
      if (fieldErrors && fieldErrors.length > 0) {
        const formatted = fieldErrors
          .map((e) => {
            const locParts = Array.isArray(e.loc)
              ? e.loc.filter((p) => p !== "body").map(String)
              : [];
            const field = locParts.join(".");
            const msg = e.msg || "Invalid value";
            return field ? `${field}: ${msg}` : msg;
          })
          .join(" | ");
        message = formatted || payload?.error?.message || message;
      } else if (payload?.error?.message) {
        message = payload.error.message;
      } else if (typeof payload?.detail === "string" && payload.detail.trim()) {
        message = payload.detail;
      }
    } catch {
      // Keep default HTTP status message.
    }

    const isAuthCredentialEndpoint =
      path.includes("/auth/login") || path.includes("/auth/signup");
    if (response.status === 401 && !isAuthCredentialEndpoint) {
      handleUnauthorized();
      throw new ApiError("Please sign in to continue.", 401);
    }

    throw new ApiError(message, response.status);
  }

  return (await response.json()) as T;
}
