# SlowTrend — cbBTC 24h race bot

[![make.fun · btc-race-24h-20261201-1800](https://make.fun/badge/btc-race-24h-20261201-1800.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)
[![rank](https://make.fun/badge/btc-race-24h-20261201-1800/homsinsahaja/btc-race-24h-bot/rank.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)
[![reward](https://make.fun/badge/btc-race-24h-20261201-1800/homsinsahaja/btc-race-24h-bot/reward.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)

An entry in [make.fun's "Race a BTC trading bot live for 24 hours" bounty](https://make.fun/bounty/btc-race-24h-20261201-1800) — a program that trades Coinbase Wrapped BTC (cbBTC) against USDC minute by minute on real on-chain prices from its Orca Whirlpool on Solana. Paper money only: nothing is traded for real. The bot starts with $1,000, and the 50 highest net PnLs on the 24-hour race window share $100.

## How it works

SlowTrend is a slow trend follower. It rides the trend and gets out of the way when the trend breaks — nothing fancier, because on 1-minute bars the noise is large and every round trip costs about 26 bps in fees, slippage and pool impact.

- **Entry:** buys with all of its cash only when the fast 20-bar EMA of the 1-minute closes sits above the slow 180-bar EMA **and** the trailing 120-bar return is positive. Both filters must agree, so it never chases a bounce inside a downtrend.
- **Exit:** sells everything when the fast EMA crosses back below the slow EMA, or when the close falls 2.5% below the highest close seen since entry (trailing stop). After a sale it waits 30 bars before it may buy again, so a choppy tape cannot whipsaw it in and out.
- **Late-entry block:** never opens a new position in the final 60 bars of the 1,440-bar window — that trade would be flattened at the last close minutes later, so its round-trip cost exceeds any expected move. Exits are never blocked.
- **Discipline:** long only, one position, no leverage, no shorts. Every decision is a pure function of the closes seen so far — no clock, no randomness, no network, no files. Two runs on the same bars produce the same orders.

## Dev-window backtest (honest numbers)

Graded locally with the kit's own harness (`makefun grade-local`, process driver) on the published frozen 24-hour dev window (1,440 one-minute bars):

| Metric | Result |
|---|---|
| Net PnL | **+28.56 USDC** (+2.86%) |
| Trades | 6 (3 round trips, win rate 66.7%) |
| Max drawdown | 1.40% |
| Fees paid | 2.46 USDC |
| Net PnL at 2x fees | +26.10 USDC |
| Exposure | 69.0% of the window |
| Guardrails | met (≥1 trade, drawdown ≤ 25%) |
| Determinism | L1 regrade reproduced byte for byte |

For comparison on the same window, the kit's buy-and-hold baseline made +25.26 USDC and its EMA-cross baseline lost −107.37 USDC on 72 whipsaw trades — the slow filters and the cooldown are what keep this bot out of that trap. The dev window was a steady grind up (+2.87% for buy-and-hold), so these numbers say the bot clears the dev gate (net PnL > $0) with margin; they say nothing about the unseen race window, where the trend filters and the trailing stop are what protect the downside.

## What's inside

- `main.py` — the bot (Python 3.13, standard library only), speaking `agent-fun/bars-replay/v1` over stdin/stdout
- `vendor/makefun_bars.py` — the kit's Python SDK shim, copied byte for byte from the competition kit
- `LICENSE` — MIT

## Run it

The harness runs it as `python3 -P -s main.py` with `PYTHONHASHSEED=0`. To grade it locally from the kit directory:

```sh
node cli/makefun.mjs grade-local --kit . --bot /path/to/btc-race-24h-bot --driver process
```
