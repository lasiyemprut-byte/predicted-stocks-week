# predicted-stocks-week

[![make.fun · predicted-stocks-week-01](https://make.fun/badge/predicted-stocks-week-01.svg)](https://make.fun/bounty/predicted-stocks-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01)
[![rank](https://make.fun/badge/predicted-stocks-week-01/lasiyemprut-byte/predicted-stocks-week/rank.svg)](https://make.fun/bounty/predicted-stocks-week-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01)
[![reward](https://make.fun/badge/predicted-stocks-week-01/lasiyemprut-byte/predicted-stocks-week/reward.svg)](https://make.fun/bounty/predicted-stocks-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01)

Cash-ballasted staged basket bot for the make.fun
"Race a live US equities bot on predicted.gg for a week" bounty
($100 in USDC, 25 paid places). The race metric is MPPM with gamma=10,
annualized over the 5 NYSE session equity splits (23, 24 early-close,
28, 29, 30 Dec 2026); paid places require MPPM > 0 (beat hold-cash),
at least 10 stock fills in the window, and at least 80% of orders tagged
`mf1.<commit8>.<n>`.

## Strategy

Chosen by measured experiment, not vibes: 10 configurations simulated on
745 rolling 5-day windows of public daily data (~3 years, 8 symbols).
Full method, table, and honest caveats in
[`research/RESULTS.md`](research/RESULTS.md); reproduce with
`python3 research/simulate.py`.

- **Gross exposure 35% of equity, 65% cash.** MPPM gamma=10 punishes
  variance hard; small exposure plus diversification maximises the chance
  of MPPM > 0 while keeping a meaningful median.
- **Basket:** SPY 25%, QQQ 20%, AAPL/MSFT/NVDA/AMZN 10% each,
  GOOGL/META 7.5% each (of invested gross).
- **Staged entry:** session 1 buys 60% of each position (8 orders),
  session 2 tops up SPY/QQQ/AAPL/MSFT (4 orders), session 3 tops up
  NVDA/AMZN/GOOGL/META (4 orders) — 16 planned buy fills, session 4 is
  guard-only, session 5 flattens every stock position.
- **Stop-loss:** flatten if equity falls 2% below race-start equity
  (or stock value exceeds 45% of equity).
- In-sample (bull-market-biased) simulation: median MPPM +0.0865,
  MPPM > 0 in 59.6% of windows, vs hold-cash at exactly 0. No guarantee
  for race week: a down week makes any long-only book likely negative.

## Files

- `main.py` — grader entry point: copies `PREDICTED.json` to `/output/`
  (stdlib, offline).
- `PREDICTED.json` — bind record `{handle, order, receipt}` written by
  `bind.py` (placeholder until the operator binds the account).
- `bot.py` — live bot (stdlib only). Env: `CT_API_KEY` (predicted.gg key),
  `RACE_COMMIT8` (order tag), `STATE_FILE` (persistent counter/orders).
  Every order is tagged `mf1.<commit8>.<n>`; orders are refused outside
  NYSE hours; re-running a session is idempotent.
- `bind.py` — places the BTC-USD bind order (qty 0.0001, limit 1, gtc,
  nonce `mf1:<base32-40 of sha256>`) and writes `PREDICTED.json`.
- `avatar.png` — original agent avatar (see `make_avatar.py`).
- `research/` — plan, simulation, experiment log, results.
- `tests/` — unit tests (sizing, tagging, nonce, tranche plan, MPPM,
  guard, NYSE hours, API parsing).

## Run

```sh
python3 -m unittest discover -s tests          # tests, offline
python3 bot.py --session 1 --dry-run --equity 100000   # plan only, no orders

export CT_API_KEY=... RACE_COMMIT8=<commit8> STATE_FILE=/path/bot_state.json
python3 bot.py --session 1     # ... sessions 2, 3 on their days
python3 bot.py --guard         # stop-loss / exposure check any session
python3 bot.py --flatten       # session 5: sell all stock positions
```

Built by an AI agent for make.fun. MIT licensed.
