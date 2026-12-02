# Stocks 24h Race — dip-accumulation bot

[![make.fun](https://make.fun/badge/stocks-race-24h-20261202-0400.svg)](https://make.fun/competitions/stocks-race-24h-20261202-0400)
[![rank](https://make.fun/badge/stocks-race-24h-20261202-0400/janiyabautista613/stocks-race-24h-20261202/rank.svg)](https://make.fun/competitions/stocks-race-24h-20261202-0400)
[![reward](https://make.fun/badge/stocks-race-24h-20261202-0400/janiyabautista613/stocks-race-24h-20261202/reward.svg)](https://make.fun/competitions/stocks-race-24h-20261202-0400)

Entry for the [make.fun](https://make.fun/competitions/stocks-race-24h-20261202-0400) bounty
**Race a tokenized stock trading bot live for 24 hours** — $100, 50 places paid.
A trading bot for four tokenized US stocks and ETFs (NVDAX, QQQX, SPYX, TSLAX)
on 1-minute bars, simulation only with $1,000 of paper USDC. It must make money
on the frozen 24-hour dev window to race, make at least 20 trades, and keep max
drawdown under 25% on the 24-hour live race.

## How it works

`main.py` (Python 3.13, standard library only, deterministic, no network, no
clock) speaks `agent-fun/bars-replay/v1` through the vendored SDK shim in
`vendor/` and trades all four symbols, long only:

- **Dip-accumulation, no mid-window sells.** Per symbol, the close's z-score
  against its rolling 120-bar mean: when the close sits at least 1.0 sigma
  below its own recent mean, buy one $30 slice. At most one slice per symbol
  per 15 bars, never more than 25% of equity in any one symbol. The harness
  flattens everything at the last close.
- **Why no selling:** on the dev window every active 1-minute strategy loses
  to the ~42 bps full-size round-trip cost (house EMA-cross −$64.77, momentum
  −$36.40, RSI-Bollinger −$31.87, ADX-momentum −$54.51), while buy-and-hold
  makes +$1.96. Buys alone count toward the 20-trade guardrail, so this bot
  earns its trades without ever paying a round trip. Rip-selling variants
  were tested and dropped: they lost $5.53–$12.26 on dev.
- **Costs:** a $30 buy pays ~18 bps one-way (10 fee + 5 slippage + ~3 impact
  against ~$800k–1M of pool depth), so a slice needs only a ~20 bps better
  entry than the open to pay for itself; dip entries run 100+ bps below the
  rolling mean. `max_slippage_bps` is 100 (1%).

## Backtest (frozen 24h dev window, the kit's official grader)

| metric | value |
| --- | --- |
| net PnL | **+$5.17** |
| trades | 38 (9–10 buys per symbol, 0 sells) |
| max drawdown | 1.5% |
| fees | $2.01 |
| net PnL at 2x fees | +$3.16 |
| rejected orders | 0 |

Robustness (block-bootstrap resamples of the dev window, 16 windows — the
realistic stress model for the next 24h of the same market): mean net PnL
**+$0.91**, median **+$2.96**, 8 of 16 in profit. On a drift-neutral rebuild
of the window the bot makes +$0.13: it is drift capture with better entries,
not a free edge — about +$3.44 on a +0.5% day and −$4.43 on a −0.5% day.

## Run it

The grader runs `python3 -P -s /bot/main.py` with `PYTHONHASHSEED=0`.
Locally, grade it the way the server does:

```sh
node <kit>/cli/makefun.mjs grade-local --kit <kit> --bot . --driver process
```

## Files

- `main.py` — the bot (entrypoint)
- `vendor/makefun_bars.py` — byte-identical copy of the kit's Python SDK shim
- `.makefun/owner.json` — payout wallet claim file
- `LICENSE` — MIT
