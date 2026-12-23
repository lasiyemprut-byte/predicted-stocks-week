#!/usr/bin/env python3
"""Rolling 5-day window simulation for predicted-stocks-week-01.

Downloads daily adjclose from the public Yahoo chart API for the basket,
then evaluates <=10 strategy configurations on every rolling 5-trading-day
window (~3 years). Metric: MPPM gamma=10, annualized with 252, computed
from the 5 daily portfolio returns of the window:

    MPPM = 252 / (1 - gamma) * ln( mean( (1 + r_t) ** (1 - gamma) ) )

Hold-cash is exactly 0. Buys are assumed at the open of each session day
(daily return = adjclose / prev adjclose), flatten near the close of day 5
(full day-5 return captured). Stop-loss exits are assumed at the close
that triggers them (remaining window returns = 0); this is slightly
optimistic vs a next-open exit and is noted in RESULTS.md.

Stdlib only. Run: python3 research/simulate.py
Writes research/experiments.jsonl and prints a table.
"""
import json
import math
import os
import statistics
import urllib.request

SYMBOLS = ["SPY", "QQQ", "AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META"]
BASKET = {"SPY": 0.25, "QQQ": 0.20, "AAPL": 0.10, "MSFT": 0.10,
          "NVDA": 0.10, "AMZN": 0.10, "GOOGL": 0.075, "META": 0.075}
ETF_ONLY = {"SPY": 0.60, "QQQ": 0.40}
MEGA_ONLY = {s: 1.0 / 6 for s in ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META"]}
STAGED = [0.60, 0.86, 1.00, 1.00, 1.00]   # fraction of target gross active per day
FLAT = [1.00, 1.00, 1.00, 1.00, 1.00]
GAMMA = 10.0


def fetch_adjclose(symbol, range_="3y"):
    url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
           f"?range={range_}&interval=1d&events=div,split")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.load(resp)
    result = data["chart"]["result"][0]
    stamps = result["timestamp"]
    adj = result["indicators"]["adjclose"][0]["adjclose"]
    return {ts: px for ts, px in zip(stamps, adj) if px}


def aligned_returns():
    series = {s: fetch_adjclose(s) for s in SYMBOLS}
    common = sorted(set.intersection(*[set(v) for v in series.values()]))
    returns = {s: [] for s in SYMBOLS}
    dates = []
    for i in range(1, len(common)):
        prev, cur = common[i - 1], common[i]
        # skip gaps > 5 calendar days (data holes), keep normal weekends/holidays
        if cur - prev > 5 * 86400:
            continue
        for s in SYMBOLS:
            returns[s].append(series[s][cur] / series[s][prev] - 1.0)
        dates.append(cur)
    return dates, returns


def mppm(daily_returns, gamma=GAMMA):
    vals = [(1.0 + r) ** (1.0 - gamma) for r in daily_returns]
    return 252.0 / (1.0 - gamma) * math.log(sum(vals) / len(vals))


def window_portfolio_returns(weights, gross, schedule, rets, start, stop=None):
    """5 daily portfolio returns for the window starting at index `start`."""
    out = []
    cum = 1.0
    stopped = False
    for d in range(5):
        if stopped:
            out.append(0.0)
            continue
        basket_r = sum(w * rets[s][start + d] for s, w in weights.items())
        r = gross * schedule[d] * basket_r
        out.append(r)
        cum *= (1.0 + r)
        if stop is not None and cum - 1.0 <= stop and d < 4:
            stopped = True
    return out


def evaluate(name, weights, gross, schedule, rets, n, stop=None):
    scores = []
    for start in range(0, n - 4):
        pr = window_portfolio_returns(weights, gross, schedule, rets, start, stop)
        scores.append(mppm(pr))
    scores.sort()
    k = len(scores)
    return {
        "experiment": name,
        "weights": {s: round(w, 4) for s, w in weights.items()},
        "gross_exposure": gross,
        "schedule": schedule,
        "stop_loss": stop,
        "windows": k,
        "mppm_median": round(statistics.median(scores), 4),
        "mppm_mean": round(statistics.fmean(scores), 4),
        "mppm_p10": round(scores[int(0.10 * k)], 4),
        "mppm_worst": round(scores[0], 4),
        "pct_windows_mppm_gt_0": round(100.0 * sum(1 for s in scores if s > 0) / k, 2),
    }


def main():
    dates, rets = aligned_returns()
    n = len(dates)
    import datetime
    first = datetime.datetime.fromtimestamp(dates[0], datetime.timezone.utc).date()
    last = datetime.datetime.fromtimestamp(dates[-1], datetime.timezone.utc).date()
    print(f"aligned daily returns: {n} ({first} .. {last}), windows: {n - 4}")

    experiments = [
        ("E1 SPY 100% buy-hold (reference)", {"SPY": 1.0}, 1.00, FLAT, None),
        ("E2 basket staged gross 15%", BASKET, 0.15, STAGED, None),
        ("E3 basket staged gross 25%", BASKET, 0.25, STAGED, None),
        ("E4 basket staged gross 35%", BASKET, 0.35, STAGED, None),
        ("E5 basket staged gross 50%", BASKET, 0.50, STAGED, None),
        ("E6 basket staged 25% + stop -2%", BASKET, 0.25, STAGED, -0.02),
        ("E7 basket staged 35% + stop -2%", BASKET, 0.35, STAGED, -0.02),
        ("E8 ETF-only staged 25%", ETF_ONLY, 0.25, STAGED, None),
        ("E9 mega-only staged 25%", MEGA_ONLY, 0.25, STAGED, None),
        ("E10 basket flat (no staging) 25%", BASKET, 0.25, FLAT, None),
    ]
    rows = []
    for name, w, g, sched, stop in experiments:
        row = evaluate(name, w, g, sched, rets, n, stop)
        rows.append(row)
        print(f"{name:38s} median {row['mppm_median']:+.4f}  mean {row['mppm_mean']:+.4f}  "
              f"p10 {row['mppm_p10']:+.4f}  worst {row['mppm_worst']:+.4f}  "
              f">0 {row['pct_windows_mppm_gt_0']:.1f}%")
    print("hold-cash reference: MPPM = 0.0000 in every window")

    out_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "experiments.jsonl")
    with open(out_path, "w") as f:
        for row in rows:
            f.write(json.dumps(row) + "\n")
    print(f"wrote {out_path}")


if __name__ == "__main__":
    main()
