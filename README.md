# py-webhook-dispatcher

Outbound webhook worker with HMAC-SHA256 signing, exponential backoff retries, SQLite persistence, and dead-letter logging.

Built in Python for FastAPI and modern backend engineering—production-ready, async-friendly, and tested offline without external services.

## Problem

A single failed HTTP call should not lose a business event. This dispatcher persists every delivery, signs each attempt, backs off between failures, and moves exhausted deliveries to a dead-letter state for inspection.

## Quickstart

1. Install:

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
```

2. Enqueue an event:

```bash
export WEBHOOK_SECRET='replace-with-a-long-secret'
py-webhook-dispatcher enqueue https://example.com/hook --event user.created --data '{"id": 1}' --db webhooks.db
```

3. Process due deliveries and inspect counts:

```bash
py-webhook-dispatcher process --db webhooks.db --json
py-webhook-dispatcher stats --db webhooks.db
```

## Architecture

`DeliveryStore` persists deliveries in SQLite. `WebhookDispatcher` signs timestamp-prefixed bodies, sends `x-webhook-event`, `x-webhook-id`, `x-webhook-timestamp`, and `x-webhook-signature` headers, then marks each row delivered, pending with a backoff time, or `dead_letter` after `max_attempts`.

## Usage

```python
from py_webhook_dispatcher import DeliveryStore, WebhookDispatcher

store = DeliveryStore("webhooks.db")
store.enqueue("https://example.com/hook", "user.created", {"id": 1})
print(store.stats())
```

CLI commands: `enqueue URL --event EVENT --data JSON [--db PATH] [--max-attempts N]`, `process [--db PATH] [--secret-env NAME] [--limit N] [--json]`, and `stats [--db PATH]`.

## License

Apache-2.0. See [LICENSE](LICENSE).
