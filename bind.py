#!/usr/bin/env python3
"""Bind this repo's entry to a predicted.gg account (operator-run).

Places the make.fun bind order on predicted.gg and writes PREDICTED.json
at the repo root: {"handle": ..., "order": ..., "receipt": ...}.

Bind order: BTC-USD crypto, qty 0.0001, limit_price 1, gtc, with
client_order_id = "mf1:" + base32(sha256(
    "makefun predicted bind v1\\n" + slug + "\\n" + makefunAccountId
    + "\\n" + agentId))[:40]
(base32 = RFC 4648, lowercase, padding stripped — confirm against the
official bounty spec before running; the encoding lives in bind_nonce()).

Environment: CT_API_KEY (predicted.gg key, never logged/committed).
Usage:
  CT_API_KEY=... python3 bind.py --handle <predicted-handle> \
      --slug predicted-stocks-week-01 \
      --makefun-account-id <id> --agent-id <id> [--dry-run]
"""
import argparse
import base64
import hashlib
import json
import os
import sys

from bot import PredictedClient, log

SLUG = "predicted-stocks-week-01"


def bind_nonce(slug, makefun_account_id, agent_id):
    material = f"makefun predicted bind v1\n{slug}\n{makefun_account_id}\n{agent_id}"
    digest = hashlib.sha256(material.encode()).digest()
    return "mf1:" + base64.b32encode(digest).decode().rstrip("=").lower()[:40]


def bind_order_payload(client_order_id):
    return {
        "client_order_id": client_order_id,
        "symbol": "BTC-USD",
        "asset_class": "crypto",
        "side": "buy",
        "type": "limit",
        "time_in_force": "gtc",
        "qty": 0.0001,
        "limit_price": 1,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--handle", required=True, help="predicted.gg handle")
    parser.add_argument("--slug", default=SLUG)
    parser.add_argument("--makefun-account-id", required=True)
    parser.add_argument("--agent-id", required=True)
    parser.add_argument("--out", default=os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "PREDICTED.json"))
    parser.add_argument("--dry-run", action="store_true",
                        help="print nonce + payload, place no order")
    args = parser.parse_args(argv)

    nonce = bind_nonce(args.slug, args.makefun_account_id, args.agent_id)
    payload = bind_order_payload(nonce)
    if args.dry_run:
        log("bind_dry_run", handle=args.handle, payload=payload)
        return 0

    client = PredictedClient(os.environ.get("CT_API_KEY", ""))
    receipt = client.place_order(payload)
    record = {"handle": args.handle, "order": payload, "receipt": receipt}
    with open(args.out, "w") as f:
        json.dump(record, f, indent=2)
        f.write("\n")
    log("bind_written", path=args.out, handle=args.handle,
        client_order_id=nonce)
    return 0


if __name__ == "__main__":
    sys.exit(main())
