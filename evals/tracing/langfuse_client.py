"""Fail-open Langfuse tracer with PII masking for Twiggy eval runs.

If `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY` are configured and the
`langfuse` SDK is installed, traces and scores are shipped to Langfuse.
Otherwise, every trace is persisted locally to `evals/reports/langfuse_traces.jsonl`
so offline/local runs keep full observability with zero crashes.
"""

from __future__ import annotations

import json
import os
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_PHONE_RE = re.compile(r"\b(?:\+91[-\s]?)?[6-9]\d{9}\b")
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_JWT_RE = re.compile(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b")

TRACE_FALLBACK_PATH = Path(__file__).resolve().parents[1] / "reports" / "langfuse_traces.jsonl"


def mask_pii(text: str) -> str:
    """Mask phone numbers, email addresses, and JWT tokens before logging traces."""
    masked = _PHONE_RE.sub("***PHONE***", text)
    masked = _EMAIL_RE.sub("***EMAIL***", masked)
    masked = _JWT_RE.sub("***TOKEN***", masked)
    return masked


class EvalLangfuseTracer:
    """Lightweight fail-open tracer supporting Langfuse Cloud, self-hosted, or local JSONL."""

    def __init__(self, run_id: str, model: str, provider: str) -> None:
        self.run_id = run_id
        self.model = model
        self.provider = provider
        self._client: Any = None
        self.mode = "local_jsonl"

        pub = os.getenv("LANGFUSE_PUBLIC_KEY", "").strip()
        sec = os.getenv("LANGFUSE_SECRET_KEY", "").strip()
        if pub and sec:
            try:
                from langfuse import Langfuse  # type: ignore[import-not-found]

                self._client = Langfuse(
                    public_key=pub,
                    secret_key=sec,
                    host=os.getenv("LANGFUSE_HOST", "http://localhost:3001"),
                )
                self.mode = "langfuse_sdk"
            except Exception:
                self._client = None
                self.mode = "local_jsonl"

        TRACE_FALLBACK_PATH.parent.mkdir(parents=True, exist_ok=True)

    def log_case(
        self,
        *,
        case_id: str,
        category: str,
        prompt: str,
        reply: str,
        tools_used: list[str],
        latency_ms: int,
        passed: bool,
        metric_scores: dict[str, Any],
    ) -> None:
        safe_prompt = mask_pii(prompt)
        safe_reply = mask_pii(reply)
        record = {
            "timestamp": datetime.now(UTC).isoformat(),
            "run_id": self.run_id,
            "provider": self.provider,
            "model": self.model,
            "case_id": case_id,
            "category": category,
            "prompt": safe_prompt[:500],
            "reply": safe_reply[:500],
            "tools_used": tools_used,
            "latency_ms": latency_ms,
            "passed": passed,
            "scores": {k: v.get("score", 0.0) for k, v in metric_scores.items()},
        }
        with TRACE_FALLBACK_PATH.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")

        if self._client is not None:
            try:
                trace = self._client.trace(
                    name=f"twiggy-eval:{case_id}",
                    session_id=self.run_id,
                    input=safe_prompt,
                    output=safe_reply,
                    metadata={
                        "category": category,
                        "provider": self.provider,
                        "model": self.model,
                        "tools_used": tools_used,
                        "latency_ms": latency_ms,
                    },
                )
                for name, details in metric_scores.items():
                    trace.score(name=name, value=float(details.get("score", 0.0)))
            except Exception:
                pass

    def flush(self) -> None:
        if self._client is not None:
            try:
                self._client.flush()
            except Exception:
                pass
