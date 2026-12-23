import base64
import hashlib
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import bind
import bot
import main as entry_main


class TestSizingAndTranchePlan(unittest.TestCase):
    def test_basket_weights_sum_to_one(self):
        self.assertAlmostEqual(sum(bot.BASKET.values()), 1.0, places=9)

    def test_gross_exposure_is_35_percent(self):
        self.assertEqual(bot.GROSS_EXPOSURE, 0.35)

    def test_session1_buys_60_percent_of_each_target(self):
        equity = 100_000.0
        plan = bot.tranche_plan(1, equity)
        self.assertEqual(len(plan), 8)
        for order in plan:
            target = equity * bot.GROSS_EXPOSURE * bot.BASKET[order["symbol"]]
            self.assertAlmostEqual(order["notional"], 0.60 * target, places=2)
            self.assertEqual(order["side"], "buy")

    def test_session2_and_3_top_up_to_full_target(self):
        equity = 100_000.0
        totals = {}
        for session in (1, 2, 3):
            for order in bot.tranche_plan(session, equity):
                totals[order["symbol"]] = totals.get(order["symbol"], 0.0) + order["notional"]
        for symbol, weight in bot.BASKET.items():
            self.assertAlmostEqual(
                totals[symbol], equity * bot.GROSS_EXPOSURE * weight, places=2)

    def test_total_buy_fills_at_least_12(self):
        fills = sum(len(bot.tranche_plan(s, 100_000.0)) for s in range(1, 6))
        self.assertGreaterEqual(fills, 12)

    def test_sessions_4_and_5_have_no_buys(self):
        self.assertEqual(bot.tranche_plan(4, 100_000.0), [])
        self.assertEqual(bot.tranche_plan(5, 100_000.0), [])

    def test_plan_never_exceeds_gross_cap(self):
        equity = 50_000.0
        total = sum(o["notional"] for s in (1, 2, 3)
                    for o in bot.tranche_plan(s, equity))
        self.assertLessEqual(total, equity * bot.GROSS_EXPOSURE + 0.01)

    def test_invalid_session_rejected(self):
        with self.assertRaises(ValueError):
            bot.tranche_plan(6, 100_000.0)


class TestTagging(unittest.TestCase):
    def test_client_order_id_format_and_counter(self):
        state = {"counter": 0}
        first = bot.next_client_order_id(state, "abc12345")
        second = bot.next_client_order_id(state, "abc12345")
        self.assertEqual(first, "mf1.abc12345.1")
        self.assertEqual(second, "mf1.abc12345.2")
        self.assertEqual(state["counter"], 2)

    def test_bad_commit8_rejected(self):
        with self.assertRaises(ValueError):
            bot.next_client_order_id({"counter": 0}, "not-hex!")
        with self.assertRaises(ValueError):
            bot.next_client_order_id({"counter": 0}, "abc123")

    def test_order_payload_is_tagged_stock_market_day(self):
        payload = bot.order_payload("mf1.abc12345.1", "SPY", "buy", notional=1000.0)
        self.assertEqual(payload["client_order_id"], "mf1.abc12345.1")
        self.assertEqual(payload["symbol"], "SPY")
        self.assertEqual(payload["asset_class"], "stock")
        self.assertEqual(payload["side"], "buy")
        self.assertEqual(payload["type"], "market")
        self.assertEqual(payload["time_in_force"], "day")
        self.assertEqual(payload["notional"], 1000.0)
        self.assertNotIn("qty", payload)


class TestMppm(unittest.TestCase):
    def test_hold_cash_is_zero(self):
        self.assertAlmostEqual(bot.mppm([0.0] * 5), 0.0, places=12)

    def test_positive_steady_returns_positive_mppm(self):
        self.assertGreater(bot.mppm([0.001] * 5), 0.0)

    def test_volatility_penalised_vs_same_mean(self):
        steady = bot.mppm([0.002] * 5)
        volatile = bot.mppm([0.022, -0.018, 0.022, -0.018, 0.002])
        self.assertLess(volatile, steady)


class TestGuardAndHours(unittest.TestCase):
    def test_stop_loss_triggers_at_minus_2_percent(self):
        self.assertEqual(bot.guard_decision(97_900.0, 100_000.0, 30_000.0), "flatten")
        self.assertEqual(bot.guard_decision(99_000.0, 100_000.0, 30_000.0), "ok")

    def test_excess_exposure_triggers_flatten(self):
        self.assertEqual(bot.guard_decision(100_000.0, 100_000.0, 60_000.0), "flatten")

    def test_nyse_hours(self):
        # 2026-12-23 15:00 UTC = 10:00 EST, regular session
        self.assertTrue(bot.is_nyse_open(datetime(2026, 12, 23, 15, 0, tzinfo=timezone.utc)))
        # 2026-12-23 13:00 UTC = 08:00 EST, pre-market
        self.assertFalse(bot.is_nyse_open(datetime(2026, 12, 23, 13, 0, tzinfo=timezone.utc)))
        # 2026-12-24 early close 13:00 EST = 18:00 UTC; 19:00 UTC is after close
        self.assertFalse(bot.is_nyse_open(datetime(2026, 12, 24, 19, 0, tzinfo=timezone.utc)))
        self.assertTrue(bot.is_nyse_open(datetime(2026, 12, 24, 17, 0, tzinfo=timezone.utc)))
        # 2026-12-26 is a Saturday
        self.assertFalse(bot.is_nyse_open(datetime(2026, 12, 26, 15, 0, tzinfo=timezone.utc)))
        # 2026-12-25 Christmas holiday (Friday)
        self.assertFalse(bot.is_nyse_open(datetime(2026, 12, 25, 15, 0, tzinfo=timezone.utc)))


class TestBindNonce(unittest.TestCase):
    def test_nonce_vector(self):
        slug, account, agent = "predicted-stocks-week-01", "acct-1", "agent-1"
        digest = hashlib.sha256(
            f"makefun predicted bind v1\n{slug}\n{account}\n{agent}".encode()).digest()
        expected = "mf1:" + base64.b32encode(digest).decode().rstrip("=").lower()[:40]
        self.assertEqual(bind.bind_nonce(slug, account, agent), expected)
        self.assertEqual(len(bind.bind_nonce(slug, account, agent)), 4 + 40)

    def test_bind_order_payload(self):
        payload = bind.bind_order_payload("mf1:abc")
        self.assertEqual(payload["symbol"], "BTC-USD")
        self.assertEqual(payload["asset_class"], "crypto")
        self.assertEqual(payload["qty"], 0.0001)
        self.assertEqual(payload["limit_price"], 1)
        self.assertEqual(payload["time_in_force"], "gtc")
        self.assertEqual(payload["client_order_id"], "mf1:abc")


class TestEntryMain(unittest.TestCase):
    def test_copy_predicted_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "src")
            out = os.path.join(tmp, "out")
            os.makedirs(src)
            with open(os.path.join(src, "PREDICTED.json"), "w") as f:
                json.dump({"handle": "x"}, f)
            dest = entry_main.copy_predicted(src, out)
            self.assertTrue(os.path.exists(dest))
            with open(dest) as f:
                self.assertEqual(json.load(f), {"handle": "x"})


class TestApiParsing(unittest.TestCase):
    def test_parse_account_flat_and_nested(self):
        self.assertEqual(bot.parse_account({"equity": "1000.5", "cash": 700}),
                         (1000.5, 700.0))
        self.assertEqual(
            bot.parse_account({"account": {"equity": 2000, "cash": 1500}}),
            (2000.0, 1500.0))

    def test_parse_positions(self):
        rows = bot.parse_positions({"positions": [
            {"symbol": "SPY", "qty": "3.5", "asset_class": "stock"},
            {"symbol": "BTC-USD", "qty": 0.0001, "asset_class": "crypto"},
        ]})
        self.assertEqual(len(rows), 2)
        stock = bot.stock_positions(rows)
        self.assertEqual([r["symbol"] for r in stock], ["SPY"])


if __name__ == "__main__":
    unittest.main()
