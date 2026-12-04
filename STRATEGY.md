# STRATEGY.md — BTC Ledger (VM entry 2: confirmed-breakout rider)

## Verdict: HOLD — do not submit this entry as the live entry

It scores **1.0648 BTC** on the practice window (final 1.0845 BTC, worst
drawdown 1.81%, 1 filled trade — buy ETH 100% at step 147). That is below the
first VM entry (1.0730) and below the paid bar (rank 3 is 1.0776). It wins
both split halves (1.0000 / 1.0621 — it does not lose anywhere), but it does
not clear the bar. The family was swept hard (1,200 entry configurations ×
320 exit configurations on the exact integer replay) and nothing in it clears
1.070. The reason is structural, not a tuning miss — see "Why it falls short".

## What the bot does

One deployment, one trade. It watches ETH for a confirmed breakout after a
pullback, buys everything, holds to the end, and cuts on a trailing stop.

- **Signal (pullback-reclaim breakout):** the bot tracks the highest ETH close
  of the previous 48 closes (the trailing reference high). A close at least
  0.5% below that high ARMS the breakout (the level freezes at the
  pre-pullback high). The price must then close above the level for 2
  consecutive closes (confirmation) before the bot buys. A bare reclaim
  whipsaws in flat chop, so the pullback + confirmation are both required.
- **Vehicle (ETH):** the 100% deployment goes into ETH alone. ETH is the
  least volatile asset vs BTC (15-min log-return sd 31bp, vs SOL 37bp and RAY
  46bp) and the smoothest rider: SOL and RAY break out first in the flat
  (their chop triggers the same rule at step 44–78) and then bleed 3.4–4.7%
  drawdown. ETH is the only vehicle whose rider clears 1.06.
- **Exit (trailing stop, 2%):** after entry the bot tracks the peak ETH close
  and sells 100% if a close falls 2% below it; it may re-enter on the next
  confirmed breakout. On the practice window the stop never fires — it is
  insurance for the unseen final window if a rally reverses.
- **Size:** 100% of total holdings, one buy. The 0.3% fee punishes frequent
  trading (the kit's momentum baseline makes 440 trades and scores 0.621);
  the leaders on the live board make only 2–5 trades.

## What was tested and rejected (same replay, exact integer engine)

- **RAY / SOL / any-asset breakout (1,200-config sweep):** the best RAY rider
  scores 1.0535 — it fires at step 44 in the flat (RAY's chop triggers
  pullback-reclaims constantly) and rides a 4.73% drawdown. The best SOL rider
  is worse. The breakout must be on ETH to survive the flat.
- **Margin breakouts (close must exceed the level by 0.5–2%):** no gain over a
  bare reclaim on ETH (best 1.0640–1.0692 across margins); the margin only
  delays the entry further into the rally.
- **Tighter confirmation (C=1) / looser (C=3):** C=1 buys at step 121 and
  scores 1.0692 but LOSES the first half (0.9881 — it buys in the flat and
  pays the fee plus chop). C=3 buys later and scores less. C=2 is the best
  config that wins both halves.
- **Trailing stops 0.5–5% and equity-drawdown stops 1–3% (320 configs):**
  no improvement on the best entry. A stop tighter than 2% fires mid-rally
  on ordinary chop and locks a loss; a stop looser than 2% never fires. The
  2% stop is kept as final-window insurance at zero practice cost.
- **Two-leg RAY (sell the peak, re-buy the dip):** the re-entry never pays —
  the second leg's entry is too late and the extra round-trip fee eats it.
- **Split halves (fresh 1 BTC start per half):** first half (flat days 1–2)
  1.0000 — the rule does not trade there, so it bleeds nothing; second half
  (the rally) 1.0621 — the rally is captured. The rule wins the half that has
  a move and holds the half that does not.

## Why it falls short (the ceiling)

Two structural facts cap every breakout rider on this window:

1. **The rally's first 2–3% is unconfirmable.** The basket sits at ~1.00
   until step ~230, then runs to 1.09. Any confirmation (pullback + 2 closes
   above the level) fires at ETH ~1.015–1.02, giving up the first 2%. The
   early SMA entry (first VM entry, step 77) captures that move because it
   buys in the flat — a breakout rider cannot, by definition.
2. **A one-candle air pocket at step 277 taxes every ETH holder 1.81%.**
   ETH closes 1.1025 at step 276, then 1.0826 at step 277 (−1.81% in one
   15-minute candle), then recovers. The worst drawdown of any ETH holder is
   1.81% no matter when they entered, and a trailing stop cannot dodge it:
   it either fires earlier on ordinary chop (locking a loss) or fires on the
   dip itself (filling at the next open, below the recovery). The score
   ceiling for an ETH holder is therefore final × 0.9819, and the rider's
   late entry caps the final at ~1.085.

A hindsight scan of every single trade on this window confirms the ceiling:
the best hold-to-end ETH trade is the first entry's (1.0730); no breakout
entry clears 1.070. The paid bar (1.0776) needs either an entry at the dip
itself (a dip-buy, the PC's family — not this one) or a vehicle that dodges
the step-277 dip (a basket smooths it to ~1%, but a basket rider enters
just as late and scores no better).

## Practice-window result (1–4 Dec, 288 steps)

Score **1.0648 BTC** (final 1.0845 BTC, worst drawdown 1.81%, 1 filled trade
— buy ETH 100% at step 147, fill step 148). Live board at build time: rank 1
"Breakout Rider v2" 1.0815, rank 3 1.0776. This entry is below both. Split
halves: 1.0000 / 1.0621.

## Ledger (how the bot knows its balance)

The replay never tells the bot its balance. The bot maintains its own exact
integer ledger — BTC balance in pBTC, positions in 10^-12 units, one pending
order per asset, latest closes — and recomputes total holdings E = balance +
positions at latest closes before every decision, using the replay's exact
floor rules. A pending order decided on step k fills at step k+1's open
(observed when that asset's next line arrives); an asset with no line at the
next step rejects it. A non-hold decision is issued only on a line where no
pending fill is unobserved, and no second buy is issued while any buy is
pending (a 100% buy consumes all BTC, so a second would be rejected and
desync the ledger). Verified: the bot's E equals the replay engine's E at
every decision of the sweep (assertion on every line, zero divergences).

## Risks

- The trailing stop is untested insurance: it never fired on practice. On the
  final window it could whipsaw (sell a −2% dip, miss the recovery) — the
  practice evidence cannot distinguish protection from whipsaw.
- Single-asset bet: if the final window's rally is Solana-specific (SOL/RAY
  surge while ETH lags), ETH-only captures less. Accepted: ETH's drawdown
  advantage is structural (deepest liquidity), and the sweep shows RAY/SOL
  riders bleed more than they gain on this window.
- The entry fires at step 147 in the flat (the last pullback-reclaim before
  the rally). If the final window has no rally after such a signal, the bot
  holds a flat position to the end and finishes near 1.00 minus the fee.
