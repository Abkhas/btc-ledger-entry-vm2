"""BTC Ledger entry-vm2: confirmed-breakout rider (Python 3.13 stdlib only).

Family: pullback-reclaim breakout. Per asset, the bot tracks a trailing reference
high (the highest close of the previous L closes). A pullback of at least P% below
that high ARMS the breakout (the level freezes at the pre-pullback high). The
price must then close above the level for C consecutive closes (confirmation)
before the bot buys 100% of holdings into that asset. Exit is a trailing stop
(T% below the peak close since entry) and/or an equity-drawdown stop (Y% below
peak equity). One asset at a time, few big trades: the 0.3% fee kills frequency.

Ledger discipline: the bot receives NO balance. It keeps its own exact integer
ledger (BTC balance in pBTC, positions in 10^-12 units, one pending order per
asset) and recomputes total holdings E from ledger + latest closes before every
decision, using the replay's exact floor rules. A pending order decided on step k
fills at step k+1's open, observed when that asset's next line arrives; if the
next line is later, the order was rejected (no candle) and nothing changed. A
non-hold decision is issued only on a line where no pending fill is unobserved,
so the ledger is exact at every decision. All comparisons are integer-exact
(basis points); no float touches a price or a balance.
"""

import json
import sys

STEP_MS = 15 * 60_000
PBTC = 10 ** 12
QTY = 10 ** 12
START = PBTC
ASSETS = ('ETH', 'SOL', 'RAY')
HOLD = {"action": "hold"}

# --- Chosen configuration (set by the sweep; see STRATEGY.md for the evidence).
DEFAULTS = dict(L=48, P_BP=50, M_BP=0, C=2, VEH='ETH', T_BP=200, Y_BP=None, REENTRY=True)


def after_fee(x):
    return x * 9970 // 10000


def value(q, p):
    return q * p // QTY


class Rider:
    def __init__(self, L=48, P_BP=100, M_BP=0, C=2, VEH='any', T_BP=None, Y_BP=None, REENTRY=True):
        self.L = L
        self.P_BP = P_BP
        self.M_BP = M_BP
        self.C = C
        self.VEH = VEH
        self.T_BP = T_BP
        self.Y_BP = Y_BP
        self.REENTRY = REENTRY
        self.hist = {a: [] for a in ASSETS}
        self.latest = {}
        self.btc = START
        self.qty = {a: 0 for a in ASSETS}
        self.pending = {}  # asset -> (side, amount, t); amount = spend (buy) or qty (sell)
        self.armed = {a: False for a in ASSETS}
        self.level = {a: None for a in ASSETS}
        self.conf = {a: 0 for a in ASSETS}
        self.peak_close = {a: 0 for a in ASSETS}
        self.peak_E = START
        self.held = None
        self.can_buy = True

    def equity(self):
        e = self.btc
        for a, q in self.qty.items():
            if q > 0:
                e += value(q, self.latest[a])
        return e

    def _resolve_pending(self, asset, t, open_):
        """Observe the fill (or rejection) of this asset's pending order, if any."""
        p = self.pending.pop(asset, None)
        if p is None:
            return
        side, amount, pt = p
        if t == pt + STEP_MS:
            if side == 'buy':
                q = after_fee(amount) * QTY // open_
                if q > 0:
                    self.btc -= amount
                    self.qty[asset] += q
                    self.held = asset
                    self.peak_close[asset] = self.latest[asset]
                    self.peak_E = self.equity()
            else:  # sell
                gross = value(amount, open_)
                self.btc += after_fee(gross)
                self.qty[asset] -= amount
                if self.qty[asset] <= 0:
                    self.held = None
        # else: t > pt + STEP_MS — the order was rejected (no candle); nothing changed.

    def decide(self, line):
        try:
            c = json.loads(line)
        except (ValueError, RecursionError):
            return HOLD
        if not isinstance(c, dict):
            return HOLD
        asset = c.get('asset')
        t = c.get('t')
        open_ = c.get('open')
        close = c.get('close')
        if asset not in ASSETS or type(t) is not int:
            return HOLD
        if not (isinstance(open_, str) and open_.isascii() and open_.isdigit()
                and isinstance(close, str) and close.isascii() and close.isdigit()):
            return HOLD
        if len(open_) > 20 or len(close) > 20:
            return HOLD
        o, k = int(open_), int(close)
        self.hist[asset].append(k)
        self.latest[asset] = k
        self._resolve_pending(asset, t, o)
        E = self.equity()

        # --- Exit: trailing stop / equity-drawdown stop on the held asset.
        # Only on the held asset's own line: a decision answers this line's asset.
        if asset == self.held and self.qty[self.held] > 0 and self.held not in self.pending:
            a = self.held
            if k > self.peak_close[a]:
                self.peak_close[a] = k
            if E > self.peak_E:
                self.peak_E = E
            fire = False
            if self.T_BP is not None and k * 10000 <= self.peak_close[a] * (10000 - self.T_BP):
                fire = True
            if self.Y_BP is not None and E * 10000 <= self.peak_E * (10000 - self.Y_BP):
                fire = True
            if fire:
                q = min(self.qty[a], E * QTY // k)
                if q > 0:
                    self.pending[a] = ('sell', q, t)
                    # A re-entry needs a fresh pullback + reclaim, not the old level.
                    self.armed[a] = False
                    self.level[a] = None
                    self.conf[a] = 0
                    if not self.REENTRY:
                        self.can_buy = False
                    return {"action": "sell", "pct": 100}
            return HOLD

        # --- Entry: pullback-reclaim breakout on this asset's line (flat only).
        # No pending order anywhere: a 100% buy consumes all BTC, so a second
        # buy in the same step would be rejected by the engine and desync the ledger.
        # The breakout needs a margin: the close must exceed the frozen level by
        # M% for C consecutive closes (a bare reclaim whipsaws in flat chop).
        if self.held is None and self.can_buy and not self.pending \
                and (self.VEH == 'any' or asset == self.VEH):
            prior = self.hist[asset][:-1][-self.L:]
            if prior:
                high_L = max(prior)
                if not self.armed[asset]:
                    if k * 10000 <= high_L * (10000 - self.P_BP):
                        self.armed[asset] = True
                        self.level[asset] = high_L
                        self.conf[asset] = 0
                else:
                    level = self.level[asset]
                    if high_L * 10000 <= level * (10000 - self.P_BP):
                        # The frozen level is stale: the recent window's high has
                        # itself fallen P% below it. Disarm and re-arm fresh.
                        self.armed[asset] = False
                        self.level[asset] = None
                        self.conf[asset] = 0
                    elif k * 10000 >= level * (10000 + self.M_BP):
                        self.conf[asset] += 1
                        if self.conf[asset] >= self.C:
                            spend = E  # pct 100
                            if spend > 0 and spend <= self.btc:
                                self.pending[asset] = ('buy', spend, t)
                                self.armed[asset] = False
                                self.level[asset] = None
                                self.conf[asset] = 0
                                return {"action": "buy", "pct": 100}
                    else:
                        self.conf[asset] = 0
        return HOLD


def main():
    bot = Rider(**DEFAULTS)
    src = sys.stdin.buffer
    out = sys.stdout
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode('utf-8', errors='replace').rstrip('\r\n')
        out.write(json.dumps(bot.decide(line), separators=(',', ':')) + '\n')
        out.flush()


if __name__ == '__main__':
    main()
