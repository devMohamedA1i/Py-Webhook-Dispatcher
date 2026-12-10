"""Signed outbound webhook delivery with retries and dead-letter handling."""

from __future__ import annotations

import hashlib
import hmac
import time

import httpx


def sign_payload(secret, body, timestamp=None):
    ts = str(int(time.time()) if timestamp is None else int(timestamp))
    message = f"{ts}.".encode() + body
    signature = hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()
    return ts, f"sha256={signature}"


def verify_signature(secret, body, timestamp, signature, tolerance=300, now=None):
    now = time.time() if now is None else float(now)
    try:
        ts = int(timestamp)
    except (TypeError, ValueError):
        return False
    if abs(now - ts) > tolerance:
        return False
    _, expected = sign_payload(secret, body, ts)
    return hmac.compare_digest(expected, signature or "")


def compute_backoff(attempt, base_seconds=1.0, max_seconds=60.0):
    return min(max_seconds, base_seconds * (2 ** max(0, attempt - 1)))


class WebhookDispatcher:
    def __init__(
        self, store, secret, transport=None, timeout=10.0, base_backoff=1.0, max_backoff=60.0
    ):
        self.store = store
        self.secret = secret
        self.transport = transport
        self.timeout = timeout
        self.base_backoff = base_backoff
        self.max_backoff = max_backoff

    async def dispatch_due(self, limit=20, now=None):
        now = time.time() if now is None else float(now)
        due = self.store.due(limit=limit, now=now)
        results = []
        async with httpx.AsyncClient(transport=self.transport, timeout=self.timeout) as client:
            for delivery in due:
                result = await self._deliver(client, delivery, now)
                results.append(result)
        return results

    async def _deliver(self, client, delivery, now):
        body = delivery["payload"].encode()
        timestamp, signature = sign_payload(self.secret, body, int(now))
        headers = {
            "content-type": "application/json",
            "x-webhook-event": delivery["event"],
            "x-webhook-id": str(delivery["id"]),
            "x-webhook-timestamp": timestamp,
            "x-webhook-signature": signature,
        }
        attempts_after = int(delivery["attempts"]) + 1
        try:
            response = await client.post(delivery["url"], content=body, headers=headers)
            status_code = response.status_code
            error = "" if status_code < 400 else f"HTTP {status_code}"
        except httpx.HTTPError as exc:
            status_code = None
            error = str(exc)
        if status_code is not None and status_code < 400:
            self.store.mark_attempt(delivery["id"], "delivered", status_code, "", now, now)
            return {"id": delivery["id"], "status": "delivered", "status_code": status_code}
        if attempts_after >= int(delivery["max_attempts"]):
            self.store.mark_attempt(delivery["id"], "dead_letter", status_code, error, now, now)
            return {
                "id": delivery["id"],
                "status": "dead_letter",
                "status_code": status_code,
                "error": error,
            }
        delay = compute_backoff(attempts_after, self.base_backoff, self.max_backoff)
        self.store.mark_attempt(delivery["id"], "pending", status_code, error, now + delay, now)
        return {
            "id": delivery["id"],
            "status": "retry_scheduled",
            "status_code": status_code,
            "error": error,
            "retry_after_seconds": delay,
        }
