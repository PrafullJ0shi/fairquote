# Strategy notes

## Target

Maker volume with PnL > 0 and an annualised hourly Sharpe above 1 on each scoring day.
Sharpe here is mean ÷ standard deviation of 24 hourly returns × √8760 ≈ 93.6, so it is above 1
whenever the mean hourly return is above about 1/94 of its standard deviation. The real bar is a
positive day with no large losing hour, which is what the limits are built for.

## Quote rule

```
fair      = mark
centre    = fair × (1 − (position / max_position) × skew_bps)
bid / ask = centre ∓ half_spread_bps × fair, snapped down / up to the tick
never cross: bid ≤ best_ask − tick, ask ≥ best_bid + tick (post-only)
```

A quote is replaced only when it has drifted `requote_ticks` from the target, which keeps the
action rate inside the venue's limits.

## When it does not quote

| Condition | Action |
| --- | --- |
| no mark and no book | wait |
| admission closed | wait; cancels still allowed |
| fair moved more than `vol_pause_bps` in the window | reduce-only quote only |
| day PnL ≤ −`max_daily_loss` | flatten, halt until next UTC day |
| after 23:52 UTC | flatten |

## Stale-level take

If `best_ask ≤ fair × (1 − take_edge_bps)` or `best_bid ≥ fair × (1 + take_edge_bps)`, send a
limit IOC at exactly that level for one lot, inside the inventory cap. With a 1.2 bps taker fee
and a 12 bps threshold the trade starts at least 10.8 bps in the money at the mark.

## What the paper simulator can and cannot say

The paper exchange fills a resting quote only when the public book trades through it, and charges
the fixed maker fee. It cannot see other bots' orders, so it understates fills during the event
and says nothing about queue position. Treat paper PnL as a check that the limits work, not as a
forecast.
