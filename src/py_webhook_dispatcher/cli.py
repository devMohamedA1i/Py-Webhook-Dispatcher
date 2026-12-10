"""CLI for py-webhook-dispatcher."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

from . import __version__
from .core import WebhookDispatcher
from .store import DeliveryStore


def build_parser():
    p = argparse.ArgumentParser(
        prog="py-webhook-dispatcher",
        description="Enqueue and deliver signed webhooks with retries.",
    )
    sub = p.add_subparsers(dest="command", required=True)
    e = sub.add_parser("enqueue", help="enqueue a signed delivery")
    e.add_argument("url")
    e.add_argument("--event", required=True)
    e.add_argument("--data", required=True, help="JSON payload")
    e.add_argument("--db", type=Path, default=Path("webhooks.db"))
    e.add_argument("--max-attempts", type=int, default=5)
    r = sub.add_parser("process", help="deliver due webhooks once")
    r.add_argument("--db", type=Path, default=Path("webhooks.db"))
    r.add_argument("--secret-env", default="WEBHOOK_SECRET")
    r.add_argument("--limit", type=int, default=20)
    r.add_argument("--json", action="store_true")
    s = sub.add_parser("stats", help="print delivery counts")
    s.add_argument("--db", type=Path, default=Path("webhooks.db"))
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        store = DeliveryStore(args.db)
        if args.command == "enqueue":
            delivery_id = store.enqueue(
                args.url, args.event, json.loads(args.data), args.max_attempts
            )
            print(delivery_id)
            return 0
        if args.command == "stats":
            print(json.dumps(store.stats(), sort_keys=True))
            return 0
        secret = os.environ.get(args.secret_env, "")
        if not secret:
            raise ValueError(f"{args.secret_env} is not set")
        results = asyncio.run(WebhookDispatcher(store, secret).dispatch_due(limit=args.limit))
        if args.json:
            print(json.dumps(results, indent=2))
        else:
            for result in results:
                print(result)
        return 0
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
