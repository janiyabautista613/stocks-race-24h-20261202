"""Stocks 24h race bot (agent-fun/bars-replay/v1): dip-accumulation across
four tokenized US stocks (NVDAX, QQQX, SPYX, TSLAX) on 1-minute bars.

Why this shape: on the frozen 24h dev window every active 1-minute strategy
loses to the ~42 bps full-size round-trip cost (the house EMA-cross bot
loses $64.77, momentum $36.40, RSI-Bollinger $31.87, ADX-momentum $54.51),
while buy-and-hold makes +$1.96. The market's intraday moves are mostly
noise around a slow upward drift, so this bot never sells mid-window: it
accumulates on dips in small slices and lets the harness flatten everything
at the last close. Buys alone count toward the 20-trade guardrail, so the
bot earns its trades without ever paying a round trip.

Strategy, all integer arithmetic, deterministic, standard library only:
  - Per symbol, track the rolling 120-bar mean and standard deviation of
    closes (a z-score). When the close sits at least 1.0 sigma below its
    rolling mean (z <= -100) the symbol is on sale relative to its own
    recent range, so buy one $30 slice.
  - At most one slice per symbol per 15 bars (cooldown), and never more
    than 25% of equity in any one symbol (the cap is 50%, so two symbols
    can never breach it together). With four symbols the book can reach
    ~100% invested, which is what captures the day's drift.
  - No take-profit, no stop-loss, no rip-selling: the sweeps showed every
    mid-window sell loses money on this market (rip-selling variants lost
    $5.53 to $12.26 on dev). The only sale is the harness's flatten.
  - The first 30 bars only build history; buys start once the z-score has
    at least 30 bars behind it.

Costs: a $30 buy pays ~18 bps one-way (10 fee + 5 slippage + ~3 impact
against ~$800k-1M of pool depth), so a slice needs only a ~20 bps better
entry than the open to pay for itself, and dip entries on this window run
100+ bps below the rolling mean. max_slippage_bps is 100 (1%) past the
close the order was decided on, far above any 1-minute gap the pools show.

Local grade (official grader, grade-local --driver process, dev window):
net PnL +$5.169684 on 38 trades (9-10 buys per symbol, 0 sells), max
drawdown 1.469%, exposure 90.3%, fees $2.006179, net at 2x fees
+$3.158656, 0 rejected orders, guardrails met, L1 regrade reproduced
byte for byte. Buy-and-hold on the same window makes +$1.96 on 4 trades. Block-bootstrap resamples of the dev window (16
windows): mean net PnL +$0.91, median +$2.96, 8 of 16 in profit. On a
drift-neutral rebuild of the window the bot makes +$0.13: it is drift
capture with better entries, not a free edge, and it loses about $4.43
on a -0.5% day and makes about $3.44 on a +0.5% day.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

# --- parameters (micro-USDC; 1 USDC = 1,000,000 quote units) ---
P = {
    "W": 120,                 # rolling window for the mean/std z-score
    "Z_ENTER": 100,           # buy when z <= -100 (1.0 sigma below the mean)
    "FRAC_BPS": 2500,         # max position per symbol: 25% of equity
    "SLICE": 30_000_000,      # $30 per buy slice
    "COOLDOWN": 15,           # bars between buys of the same symbol
    "MIN_BARS": 30,           # bars of history before the first buy
    "MAX_SLIPPAGE_BPS": 100,  # 1% past the close the order was decided on
}

SYMBOLS = ("NVDAX", "QQQX", "SPYX", "TSLAX")

# --- state ---
closes = {s: [] for s in SYMBOLS}   # every close seen, per symbol, in order
last_buy = {s: -10 ** 9 for s in SYMBOLS}  # bar seq of the last buy, per symbol
MIN_NOTIONAL = 1_000_000  # $1, from hello.fees (overridden in on_hello)


def _z_score(symbol, close):
    """The close's z-score against its rolling W-bar mean, in hundredths of
    a sigma (ints only); None before enough history."""
    c = closes[symbol]
    w = c[-P["W"]:] if len(c) > P["W"] else c
    n = len(w)
    if n < 2:
        return None
    mean = sum(w) // n
    var = sum((x - mean) * (x - mean) for x in w) // n
    std = int(var ** 0.5)
    if std <= 0:
        return None
    return (close - mean) * 100 // std


def on_hello(state):
    global MIN_NOTIONAL
    try:
        MIN_NOTIONAL = int(state.hello["fees"]["min_notional_quote_units"])
    except (KeyError, TypeError, ValueError):
        pass


def on_batch(state, batch):
    # --- fold in this batch's bars ---
    for bar in batch.get("bars", []):
        symbol = bar.get("symbol")
        if symbol in closes:
            closes[symbol].append(int(bar["c"]))

    if state.warming_up:
        return []

    orders = []
    cash_avail = state.cash
    equity = state.equity
    for symbol in SYMBOLS:
        close = state.close(symbol)
        if close is None:
            continue
        if len(closes[symbol]) < P["MIN_BARS"]:
            continue
        if state.seq - last_buy[symbol] < P["COOLDOWN"]:
            continue
        z = _z_score(symbol, close)
        if z is None or z > -P["Z_ENTER"]:
            continue
        held = state.positions.get(symbol)
        qty = held.qty if held is not None else 0
        held_val = state.value(symbol, qty, close) if qty else 0
        cap = equity * P["FRAC_BPS"] // 10000
        if held_val >= cap:
            continue
        amt = min(P["SLICE"], cap - held_val, cash_avail)
        if amt >= MIN_NOTIONAL:
            orders.append({"side": "buy", "symbol": symbol,
                           "notional_quote_units": amt,
                           "max_slippage_bps": P["MAX_SLIPPAGE_BPS"]})
            cash_avail -= amt
            last_buy[symbol] = state.seq
    return orders[:16]


makefun_bars.run(on_batch, on_hello=on_hello)
