"""Signed outbound webhook dispatcher with SQLite dead-letter storage."""

from .core import WebhookDispatcher, compute_backoff, sign_payload, verify_signature
from .store import DeliveryStore

__version__ = "0.1.0"
__all__ = [
    "DeliveryStore",
    "WebhookDispatcher",
    "compute_backoff",
    "sign_payload",
    "verify_signature",
]
