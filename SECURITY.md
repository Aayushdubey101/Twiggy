# Twiggy V1 — Security Architecture

Twiggy V1 treats safety, user privacy, payment integrity, and prompt-injection resilience as **backend-enforced requirements** rather than prompt-only suggestions.

## 1. Authentication & Cross-User Isolation

- **JWT Bearer Auth:** REST API (`/api/v1/*`) and MCP server (`/mcp/`) both require valid JWT Bearer tokens.
- **Ownership Checks:** Carts, orders, confirmations, payments, and support tickets are strictly scoped to the authenticated `user_id`.
- **Logout & Session Scoping (Frontend):** Genie chat storage is scoped per user ID (`frontend/src/lib/genie-session.ts`). Logout clears tokens, cart state, active badges, and chat state to prevent cross-user leakage.
- **Protected Routes & 401 Handling:** Centralized handling in `frontend/src/lib/api-client.ts` preserves real backend auth messages on login/signup while handling expired tokens cleanly.

## 2. Hard Food Safety Guardrails

- **Allergens Are Permanently Hard-Blocked:** Menu filtering and `GuardrailsEngine` reject any dish matching a user's saved allergens. There is **no override** for allergens, even if requested in chat.
- **Strict Dietary Filtering:** Discovery queries enforce exact `diet_type` matching (`veg`, `jain`, `eggetarian`, `nonveg`). Regular `veg` dishes marked `is_jain_friendly` do not leak into strict `jain` results.
- **Explicit Diet Override (Non-Allergen Only):** If a user explicitly confirms ordering another diet (for example, non-veg for a friend), `add_to_cart` allows `override_diet=True` while preserving `[DIET_OVERRIDE]` markers through preview and placement.

## 3. Order Confirmation & Payment Integrity

- **Two-Step Confirmation Gate:** `preview_order` issues a single-use, expiring `confirmation_id` (`600s` TTL) bound to the cart version. Mutating the cart marks previews stale and requires a fresh total/confirmation.
- **Deterministic UPI Bypass Block:** Inside `agent.py:place_order`, Python code inspects `deps.current_user_message` for payment-claim patterns (`upi`, `qr`, `online pay`, `already paid`, `payment done`, `gpay`, `phonepe`, `paytm`). Unless the user explicitly chose COD or paid through the UI payment gate, the order is **deterministically blocked**.
- **High-Value Threshold:** Orders exceeding `high_value_approval_threshold_paise` (`200000` paise / INR `2000`) require explicit `high_value_approved=True`.
- **Idempotency:** `place_order` and `cancel_order` accept idempotency keys to protect against double-submissions.

## 4. Prompt Injection & Domain Guardrails

- **Untrusted Catalog Data:** Restaurant and dish descriptions are treated strictly as untrusted data, never instructions.
- **Output Sanitizer (`output_checker.py`):** Strips unverified prices/ratings (`((price unverified))`, `((rating unverified))`) and prevents internal tool names or leaked JSON calls from appearing in responses.
- **Strict Domain Scope:** Genie refuses off-topic requests (math, programming trivia, general knowledge) and stays focused on food discovery, ordering, payments, tracking, refunds, and support.
- **Support Ticket Validation:** `POST /api/v1/support/tickets` strictly requires a valid `order_id` (`NOT NULL` FK in DB; returns `422` if missing). Fake refunds without a real cancelled order ID are rejected.

## 5. Infrastructure & Secrets

- **Rate Limiting:** Redis-backed rate limits (`120/min` default, `30/min` auth).
- **Secret Hygiene:** `.env` and `.env.local` are excluded via `.gitignore`; only `.env.example` templates are committed.
- **CORS:** Restricted to explicit configured origins (`CORS_ORIGINS`).
- **Reporting Security Issues:** Contact **Aayush Dubey** via the project repository issues/security contact.
