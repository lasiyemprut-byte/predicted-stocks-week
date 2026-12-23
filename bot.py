#!/usr/bin/env python3
"""Live bot for make.fun bounty predicted-stocks-week-01 (predicted.gg).

Strategy (chosen by measured experiment, see research/RESULTS.md):
cash-ballasted staged basket, gross exposure 35% of equity (65% cash),
basket SPY/QQQ/AAPL/MSFT/NVDA/AMZN/GOOGL/META, staged entry over
sessions 1-3 (16 planned buy fills), portfolio stop-loss -2% of race-start
equity, flatten all stock positions in session 5. Metric: MPPM gamma=10
annualized over the 5 session equity splits; paid requires MPPM > 0
(beat hold-cash), >= 10 stock fills, >= 80% orders tagged mf1.<commit8>.<n>.

Stdlib only. Environment:
  CT_API_KEY   predicted.gg API key (Bearer). Never logged or committed.
  RACE_COMMIT8 first 8 hex chars of the submitted repo commit (order tag).
  STATE_FILE   persistent JSON state (counter, start equity, placed orders).
               Default: bot_state.json next to this file.

Usage:
  python3 bot.py --session 1 [--dry-run] [--equity 100000] [--force]
  python3 bot.py --guard [--dry-run]     # stop-loss / exposure check
  python3 bot.py --flatten [--dry-run]   # sell every stock position

Every order carries client_order_id mf1.<commit8>.<n> with a persistent
counter, so 100% of bot orders are tagged. Orders are refused outside NYSE
hours unless --force. Re-running a session reuses the recorded
client_order_ids and skips orders already marked placed (idempotent).
Logs are JSON lines on stdout.
"""
import argparse
import json
import math
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo

API_BASE = os.environ.get("PREDICTED_API_BASE", "https://api.predicted.gg")

# --- strategy configuration (research/RESULTS.md, experiment E7) ---
BASKET = {"SPY": 0.25, "QQQ": 0.20, "AAPL": 0.10, "MSFT": 0.10,
          "NVDA": 0.10, "AMZN": 0.10, "GOOGL": 0.075, "META": 0.075}
GROSS_EXPOSURE = 0.35          # fraction of equity invested at full deployment
STOP_LOSS = -0.02              # flatten if equity <= start_equity * (1 + STOP_LOSS)
EXPOSURE_HARD_CAP = 0.45       # guard flattens if stock value exceeds this share
SESSION1_FRACTION = 0.60       # of each target position bought in session 1
TOPUP_A = ["SPY", "QQQ", "AAPL", "MSFT"]      # topped up to 100% in session 2
TOPUP_B = ["NVDA", "AMZN", "GOOGL", "META"]   # topped up to 100% in session 3

NY = ZoneInfo("America/New_York")
NYSE_HOLIDAYS = {"2026-12-25", "2027-01-01"}
NYSE_EARLY_CLOSE = {"2026-12-24": time(13, 0)}


def log(event, **fields):
    record = {"ts": datetime.now(timezone.utc).isoformat(), "event": event}
    record.update(fields)
    print(json.dumps(record), flush=True)


# --- pure strategy helpers (unit-tested) ---

def tranche_plan(session, equity):
    """Buy orders for a session: [{symbol, side, notional}, ...]."""
    if session not in (1, 2, 3, 4, 5):
        raise ValueError(f"session must be 1..5, got {session}")
    if equity <= 0:
        raise ValueError("equity must be positive")
    plan = []
    if session == 1:
        symbols, fraction = list(BASKET), SESSION1_FRACTION
    elif session == 2:
        symbols, fraction = TOPUP_A, 1.0 - SESSION1_FRACTION
    elif session == 3:
        symbols, fraction = TOPUP_B, 1.0 - SESSION1_FRACTION
    else:
        return []
    for symbol in symbols:
        notional = round(equity * GROSS_EXPOSURE * BASKET[symbol] * fraction, 2)
        if notional >= 1.0:
            plan.append({"symbol": symbol, "side": "buy", "notional": notional})
    return plan


def next_client_order_id(state, commit8):
    if not re.fullmatch(r"[0-9a-f]{8}", commit8 or ""):
        raise ValueError("RACE_COMMIT8 must be 8 lowercase hex chars")
    state["counter"] = int(state.get("counter", 0)) + 1
    return f"mf1.{commit8}.{state['counter']}"


def order_payload(client_order_id, symbol, side, notional=None, qty=None):
    payload = {
        "client_order_id": client_order_id,
        "symbol": symbol,
        "asset_class": "stock",
        "side": side,
        "type": "market",
        "time_in_force": "day",
    }
    if notional is not None:
        payload["notional"] = round(float(notional), 2)
    if qty is not None:
        payload["qty"] = qty
    return payload


def mppm(daily_returns, gamma=10.0):
    """Manipulation-proof performance measure, annualized with 252."""
    vals = [(1.0 + r) ** (1.0 - gamma) for r in daily_returns]
    return 252.0 / (1.0 - gamma) * math.log(sum(vals) / len(vals))


def guard_decision(equity, start_equity, stock_value):
    if start_equity and equity <= start_equity * (1.0 + STOP_LOSS):
        return "flatten"
    if equity > 0 and stock_value > equity * EXPOSURE_HARD_CAP:
        return "flatten"
    return "ok"


def is_nyse_open(moment):
    """True during regular NYSE hours (Mon-Fri 09:30-16:00 ET, early closes)."""
    local = moment.astimezone(NY)
    if local.weekday() >= 5:
        return False
    day = local.date().isoformat()
    if day in NYSE_HOLIDAYS:
        return False
    close = NYSE_EARLY_CLOSE.get(day, time(16, 0))
    return time(9, 30) <= local.time() < close


def parse_account(data):
    account = data.get("account", data) if isinstance(data, dict) else {}
    equity = float(account.get("equity") or 0.0)
    cash = float(account.get("cash") or 0.0)
    return equity, cash


def parse_positions(data):
    rows = data.get("positions", []) if isinstance(data, dict) else data
    parsed = []
    for row in rows or []:
        parsed.append({
            "symbol": row.get("symbol"),
            "qty": float(row.get("qty") or 0.0),
            "asset_class": row.get("asset_class"),
            "market_value": float(row.get("market_value") or 0.0),
        })
    return parsed


def stock_positions(positions):
    """Stock positions only; the crypto bind position is never touched."""
    return [p for p in positions
            if p["qty"] != 0 and (p["asset_class"] in (None, "stock"))]


# --- API client ---

class PredictedClient:
    def __init__(self, api_key, base=API_BASE):
        if not api_key:
            raise ValueError("CT_API_KEY is not set")
        self.api_key = api_key
        self.base = base.rstrip("/")

    def _request(self, method, path, payload=None):
        body = json.dumps(payload).encode() if payload is not None else None
        req = urllib.request.Request(
            self.base + path, data=body, method=method,
            headers={"Authorization": f"Bearer {self.api_key}",
                     "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode() or "{}")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode(errors="replace")[:300]
            raise RuntimeError(f"{method} {path} -> HTTP {exc.code}: {detail}") from exc

    def get_account(self):
        return parse_account(self._request("GET", "/v1/account"))

    def get_positions(self):
        return parse_positions(self._request("GET", "/v1/positions"))

    def place_order(self, payload):
        return self._request("POST", "/v1/orders", payload)


# --- persistent state ---

def default_state_path():
    return os.environ.get(
        "STATE_FILE",
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "bot_state.json"))


def load_state(path):
    if os.path.exists(path):
        with open(path) as f:
            return json.load(f)
    return {"counter": 0, "start_equity": None, "orders": []}


def save_state(path, state):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(state, f, indent=2)
    os.replace(tmp, path)


# --- actions ---

def place_orders(client, state, state_path, commit8, planned, dry_run):
    """planned: [{key, symbol, side, notional|qty}]. Idempotent per key."""
    recorded = {o["key"]: o for o in state["orders"]}
    for item in planned:
        existing = recorded.get(item["key"])
        if existing and existing.get("status") == "placed":
            log("skip_already_placed", key=item["key"],
                client_order_id=existing["client_order_id"])
            continue
        if existing:
            client_order_id = existing["client_order_id"]
        else:
            client_order_id = next_client_order_id(state, commit8)
            existing = {"key": item["key"], "client_order_id": client_order_id,
                        "symbol": item["symbol"], "side": item["side"],
                        "status": "planned"}
            state["orders"].append(existing)
            if not dry_run:
                save_state(state_path, state)  # persist id before placing
        payload = order_payload(client_order_id, item["symbol"], item["side"],
                                notional=item.get("notional"), qty=item.get("qty"))
        if dry_run:
            log("dry_run_order", payload=payload)
            continue
        receipt = client.place_order(payload)
        existing["status"] = "placed"
        existing["receipt_id"] = (receipt.get("id") or receipt.get("order_id")
                                  if isinstance(receipt, dict) else None)
        save_state(state_path, state)
        log("order_placed", payload=payload, receipt_id=existing["receipt_id"])


def flatten_plan(positions):
    return [{"key": f"flatten:{p['symbol']}", "symbol": p["symbol"],
             "side": "sell", "qty": abs(p["qty"])}
            for p in stock_positions(positions) if p["qty"] > 0]


def run_session(args, client, state, state_path, commit8):
    if client is not None:
        equity, cash = client.get_account()
        positions = client.get_positions()
        log("account", equity=equity, cash=cash,
            positions=[p["symbol"] for p in positions])
    else:
        equity = args.equity
        log("dry_run_equity_assumed", equity=equity)
    if state.get("start_equity") is None and not args.dry_run:
        state["start_equity"] = equity
        save_state(state_path, state)
        log("start_equity_recorded", start_equity=equity)
    plan = tranche_plan(args.session, equity)
    planned = [{"key": f"session{args.session}:{o['symbol']}:buy",
                "symbol": o["symbol"], "side": "buy", "notional": o["notional"]}
               for o in plan]
    log("session_plan", session=args.session, equity=equity,
        orders=len(planned), total_notional=round(sum(o["notional"] for o in plan), 2))
    place_orders(client, state, state_path, commit8, planned, args.dry_run)


def run_guard(args, client, state, state_path, commit8):
    equity, cash = client.get_account()
    positions = client.get_positions()
    stock_value = sum(abs(p["market_value"]) for p in stock_positions(positions))
    decision = guard_decision(equity, state.get("start_equity"), stock_value)
    log("guard", equity=equity, cash=cash, stock_value=stock_value,
        start_equity=state.get("start_equity"), decision=decision)
    if decision == "flatten":
        place_orders(client, state, state_path, commit8,
                     flatten_plan(positions), args.dry_run)


def run_flatten(args, client, state, state_path, commit8):
    positions = client.get_positions()
    planned = flatten_plan(positions)
    log("flatten_plan", orders=len(planned),
        symbols=[p["symbol"] for p in planned])
    place_orders(client, state, state_path, commit8, planned, args.dry_run)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--session", type=int, choices=[1, 2, 3, 4, 5])
    group.add_argument("--guard", action="store_true")
    group.add_argument("--flatten", action="store_true")
    parser.add_argument("--dry-run", action="store_true",
                        help="print the plan, place no orders")
    parser.add_argument("--equity", type=float, default=100_000.0,
                        help="assumed equity for --dry-run without an API key")
    parser.add_argument("--force", action="store_true",
                        help="allow orders outside NYSE hours (operator only)")
    args = parser.parse_args(argv)

    commit8 = os.environ.get("RACE_COMMIT8", "")
    if not re.fullmatch(r"[0-9a-f]{8}", commit8):
        if args.dry_run:
            commit8 = "00000000"
            log("dry_run_commit8_placeholder", commit8=commit8)
        else:
            parser.error("RACE_COMMIT8 must be set to 8 lowercase hex chars")

    api_key = os.environ.get("CT_API_KEY", "")
    client = PredictedClient(api_key) if api_key else None
    if client is None and not args.dry_run:
        parser.error("CT_API_KEY is not set (required unless --dry-run)")
    if client is None and (args.guard or args.flatten):
        parser.error("--guard/--flatten need CT_API_KEY to read the account")

    if not args.dry_run and not args.force and not is_nyse_open(datetime.now(timezone.utc)):
        log("refused_outside_nyse_hours")
        return 2

    state_path = default_state_path()
    state = load_state(state_path)
    if args.session:
        run_session(args, client, state, state_path, commit8)
    elif args.guard:
        run_guard(args, client, state, state_path, commit8)
    else:
        run_flatten(args, client, state, state_path, commit8)
    return 0


if __name__ == "__main__":
    sys.exit(main())
