import asyncio
import hashlib
import hmac

import httpx

from py_webhook_dispatcher import (
    DeliveryStore,
    WebhookDispatcher,
    compute_backoff,
    sign_payload,
    verify_signature,
)
from py_webhook_dispatcher.cli import main


def test_signature_vector():
    ts, sig = sign_payload("secret", b'{"ok":true}', 1700000000)
    expected = hmac.new(b"secret", b'1700000000.{"ok":true}', hashlib.sha256).hexdigest()
    assert (ts, sig) == ("1700000000", f"sha256={expected}")
    assert verify_signature("secret", b'{"ok":true}', ts, sig, now=1700000000)
    assert not verify_signature("secret", b"{}", ts, sig, now=1700000000)
    assert not verify_signature("secret", b'{"ok":true}', ts, sig, now=1700001000)


def test_backoff():
    assert [compute_backoff(x, 1, 10) for x in (1, 2, 3, 9)] == [1, 2, 4, 10]


def test_store_due_and_stats():
    store = DeliveryStore()
    did = store.enqueue("https://example.com/hook", "user.created", {"id": 1}, now=100)
    assert store.due(now=100)[0]["id"] == did
    assert store.stats() == {"pending": 1}


def test_dispatch_success():
    store = DeliveryStore()
    did = store.enqueue("https://example.com/hook", "user.created", {"id": 1}, now=100)

    def handler(request):
        assert request.headers["x-webhook-event"] == "user.created"
        assert request.headers["x-webhook-signature"].startswith("sha256=")
        return httpx.Response(204)

    results = asyncio.run(
        WebhookDispatcher(store, "s3cr3t", httpx.MockTransport(handler)).dispatch_due(now=100)
    )
    assert results[0]["status"] == "delivered"
    assert store.get(did)["status"] == "delivered"


def test_dispatch_retry_then_dead_letter():
    store = DeliveryStore()
    store.enqueue("https://example.com/hook", "ping", {}, max_attempts=2, now=100)

    def handler(request):
        return httpx.Response(500)

    dispatcher = WebhookDispatcher(store, "s", httpx.MockTransport(handler), base_backoff=5)
    first = asyncio.run(dispatcher.dispatch_due(now=100))
    assert first[0]["status"] == "retry_scheduled"
    second = asyncio.run(dispatcher.dispatch_due(now=200))
    assert second[0]["status"] == "dead_letter"


def test_cli_enqueue_and_stats(tmp_path, capsys, monkeypatch):
    db = tmp_path / "w.db"
    assert (
        main(
            [
                "enqueue",
                "https://example.com/hook",
                "--event",
                "ping",
                "--data",
                "{}",
                "--db",
                str(db),
            ]
        )
        == 0
    )
    assert capsys.readouterr().out.strip() == "1"
    assert main(["stats", "--db", str(db)]) == 0
    assert '"pending": 1' in capsys.readouterr().out
