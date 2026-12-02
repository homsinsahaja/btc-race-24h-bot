"""SlowTrend: a slow trend-following bot for the cbBTC 24-hour race.

Strategy, in one paragraph: the bot rides the slow trend and gets out of the
way when it breaks. It watches two exponential moving averages of the
1-minute cbBTC closes -- a fast 20-bar EMA against a slow 180-bar EMA -- and
only buys when the fast average sits above the slow one *and* the trailing
120-bar return is positive, so it never chases a dead-cat bounce inside a
downtrend. It buys with all of its cash (one position, long only, no
leverage) and then holds until the trend breaks: either the fast EMA crosses
back below the slow EMA, or the close falls 2.5% below the highest close
seen since entry (a trailing stop that caps how much of a gain -- or of the
account -- a reversal can take back). After a sale it waits 30 bars before
it may buy again, so a choppy sideways tape cannot whipsaw it in and out
bar after bar. A full round trip costs about 26 bps in fees, slippage and
pool impact, so the bot trades rarely: a handful of round trips per day,
each one needing a real move to pay for itself. It also never opens a new
position in the final 60 bars of the window: that trade would be flattened
at the last close minutes later, so its round-trip cost exceeds any
expected move.

Determinism: every decision is a pure function of the closes the harness
has sent so far. No clock, no randomness, no network, no files, no
environment reads. Two runs on the same bars produce the same orders.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bars

SYMBOL = "CBBTC"

# --- strategy parameters (tuned on the published dev window only) ---
FAST_PERIOD = 20        # fast EMA, in 1-minute bars
SLOW_PERIOD = 180       # slow EMA, in 1-minute bars
TREND_LOOKBACK = 120    # bars for the trailing-return entry filter
TRAIL_STOP = 0.025      # sell when close falls 2.5% below the peak since entry
COOLDOWN_BARS = 30      # bars to wait after a sale before buying again
MAX_SLIPPAGE_BPS = 200  # 2%: fills here move far less; a wilder gap is rejected
LATE_ENTRY_CUTOFF = 1380  # no new buys in the final 60 bars of the window:
    # both the dev and the race windows are 1,440 one-minute bars, and a
    # position opened that late is flattened at the last close minutes
    # later, so the ~13 bps round-trip cost exceeds any expected move.
    # Exits are never blocked: a stop always gets to fire.


class SlowTrend:
    """Keeps the EMAs, the entry peak and the cooldown from the bar stream."""

    def __init__(self):
        self.fast_ema = None
        self.slow_ema = None
        self.closes = []          # closes seen, oldest first (capped)
        self.peak_since_entry = None
        self.cool_until_seq = -1
        self.last_bar_t = None

    def _ema_step(self, previous, price, period):
        alpha = 2.0 / (period + 1.0)
        return price if previous is None else price * alpha + previous * (1.0 - alpha)

    def on_bar(self, close):
        """Fold one new close into the EMAs and the close history."""
        self.fast_ema = self._ema_step(self.fast_ema, close, FAST_PERIOD)
        self.slow_ema = self._ema_step(self.slow_ema, close, SLOW_PERIOD)
        self.closes.append(close)
        if len(self.closes) > TREND_LOOKBACK + 1:
            self.closes.pop(0)

    def trailing_return(self):
        """Return over the last TREND_LOOKBACK bars, or None if not enough bars."""
        if len(self.closes) <= TREND_LOOKBACK:
            return None
        oldest = self.closes[0]
        return self.closes[-1] / oldest - 1.0

    def uptrend(self):
        """True once both averages exist, the fast is above the slow, and the
        trailing 120-bar return is positive."""
        if self.fast_ema is None or self.slow_ema is None:
            return False
        ret = self.trailing_return()
        if ret is None:
            return False
        return self.fast_ema > self.slow_ema and ret > 0.0

    def should_exit(self, close):
        """True when the trend has broken or the trailing stop is hit."""
        if self.fast_ema is not None and self.slow_ema is not None:
            if self.fast_ema < self.slow_ema:
                return True
        if self.peak_since_entry is not None:
            if close < self.peak_since_entry * (1.0 - TRAIL_STOP):
                return True
        return False


BOT = SlowTrend()


def on_batch(state, batch):
    # Fold the new bar in once (a batch may carry no bar for our symbol).
    bar = None
    for candidate in batch.get("bars", []):
        if candidate.get("symbol") == SYMBOL:
            bar = candidate
            break
    if bar is not None and batch.get("t") != BOT.last_bar_t:
        BOT.last_bar_t = batch.get("t")
        BOT.on_bar(int(bar["c"]))

    close = state.close(SYMBOL)
    if close is None:
        return []
    holding = state.positions.get(SYMBOL)

    if holding is not None and holding.qty > 0:
        # Long: track the peak and exit when the trend breaks or the stop hits.
        if BOT.peak_since_entry is None or close > BOT.peak_since_entry:
            BOT.peak_since_entry = close
        if BOT.should_exit(close):
            BOT.peak_since_entry = None
            BOT.cool_until_seq = state.seq + COOLDOWN_BARS
            return [{
                "side": "sell",
                "symbol": SYMBOL,
                "qty": holding.qty,
                "max_slippage_bps": MAX_SLIPPAGE_BPS,
            }]
        return []

    # Flat: only buy into a confirmed slow uptrend, after the cooldown,
    # and never in the final hour of the window (see LATE_ENTRY_CUTOFF).
    if state.seq < SLOW_PERIOD:
        return []
    if state.seq < BOT.cool_until_seq:
        return []
    if state.seq >= LATE_ENTRY_CUTOFF:
        return []
    if state.cash < 1_000_000:  # below the 1 USDC minimum notional
        return []
    if BOT.uptrend():
        BOT.peak_since_entry = close
        return [{
            "side": "buy",
            "symbol": SYMBOL,
            "notional_quote_units": state.cash,
            "max_slippage_bps": MAX_SLIPPAGE_BPS,
        }]
    return []


makefun_bars.run(on_batch)
