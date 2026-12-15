"""Minimal SubQ Savant client (OpenAI-compatible Chat Completions, structured output).

Docs: https://docs.subq.ai/markdown/endpoints/chat-completions-api.md
      https://docs.subq.ai/markdown/using-the-api/structured-outputs.md
Notes from the docs: Savant always reasons (reasoning_effort low|high|max, never "none");
temperature must be omitted or 1; send `max_tokens` (not max_completion_tokens) and keep it
above 16,000; reasoning tokens bill as output. 429 and 502 are not charged and may be retried;
402 `insufficient_credits` means the account is out of credit: we stop at once, never retry.
"""
from __future__ import annotations

import http.client
import json
import os
import random
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from .prompts import SCHEMA
from .tokens import cost

BASE_URL = os.environ.get("SUBQ_BASE_URL", "https://api.subq.ai/v1")
MODEL = "subq-savant-1.4"
BILLING_WORDS = ("insufficient_credits", "payment", "billing", "credit", "quota")
RETRYABLE = (429, 502, 503)

_log_lock = threading.Lock()
CALL_LOG: Path | None = None  # set by the CLI; every call is appended here as one JSON line


class BillingStop(SystemExit):
    """The API reported a billing / credit problem. Never retried, never worked around."""


def build_payload(messages: list[dict], max_tokens: int, effort: str, schema: dict = SCHEMA,
                  name: str = "retraction_report") -> dict:
    return {
        "model": MODEL,
        "messages": messages,
        "reasoning_effort": effort,
        "max_tokens": max_tokens,
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": name, "strict": True, "schema": schema},
        },
    }


def _log(entry: dict) -> None:
    if CALL_LOG is None:
        return
    entry = {"time": time.strftime("%Y-%m-%dT%H:%M:%S%z"), **entry}
    with _log_lock, CALL_LOG.open("a") as fh:
        fh.write(json.dumps(entry) + "\n")


def is_billing_error(status: int, body: str) -> bool:
    b = body.lower()
    return status == 402 or (status in (400, 403) and any(w in b for w in BILLING_WORDS))


def call(payload: dict, timeout: int = 600, label: str = "call", retries: int = 3) -> tuple[dict, float]:
    key = os.environ.get("SUBQ_API_KEY", "").strip()
    if not key:
        raise SystemExit("SUBQ_API_KEY is not set.")
    data = json.dumps(payload).encode()
    for attempt in range(retries + 1):
        req = urllib.request.Request(
            BASE_URL + "/chat/completions", data=data,
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json",
                     "User-Agent": "retraction-reader/0.1"},
            method="POST",
        )
        t0 = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                resp = json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")[:500]
            _log({"label": label, "attempt": attempt, "status": e.code, "error": body[:300],
                  "seconds": round(time.perf_counter() - t0, 1)})
            if is_billing_error(e.code, body):
                raise BillingStop(f"BILLING STOP: SubQ HTTP {e.code}: {body}")
            if e.code in RETRYABLE and attempt < retries:
                time.sleep(2 ** attempt * 5 + random.random() * 3)
                continue
            raise SystemExit(f"SubQ HTTP {e.code} ({label}): {body}")
        except (urllib.error.URLError, ConnectionError, TimeoutError, http.client.HTTPException) as e:
            # Dropped connection, no status: the server may or may not have finished (and billed) it.
            _log({"label": label, "attempt": attempt, "status": None, "error": f"{type(e).__name__}: {e}"[:300],
                  "seconds": round(time.perf_counter() - t0, 1)})
            if attempt < retries:
                time.sleep(2 ** attempt * 5 + random.random() * 3)
                continue
            raise SystemExit(f"SubQ connection failed ({label}): {e}")
        dt = time.perf_counter() - t0
        u = resp.get("usage", {}) or {}
        _log({"label": label, "attempt": attempt, "status": 200, "id": resp.get("id"),
              "finish_reason": (resp.get("choices") or [{}])[0].get("finish_reason"),
              "prompt_tokens": u.get("prompt_tokens"), "completion_tokens": u.get("completion_tokens"),
              "reasoning_tokens": (u.get("completion_tokens_details") or {}).get("reasoning_tokens"),
              "cost_usd_at_assumed_list_price": round(cost(u.get("prompt_tokens", 0) or 0,
                                                          u.get("completion_tokens", 0) or 0), 6),
              "seconds": round(dt, 1)})
        return resp, dt
    raise SystemExit(f"SubQ: gave up after {retries} retries ({label})")


def parse_reply(resp: dict) -> dict:
    content = resp["choices"][0]["message"]["content"]
    return json.loads(content)
