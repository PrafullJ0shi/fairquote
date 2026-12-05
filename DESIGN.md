# fairquote — design

Written before the code. If the code and this file disagree, this file changes first.

## What it is

A standalone Python bot for the FairVenue Bot Building Hackathon (10–12 December 2026, UTC).
It trades BTCUSDC on the FairVenue native TESTNET (TS2 season 2, Arbitrum Sepolia, mock USDC)
through the official `fairvenue_schema6` client, with a bot key from "Create API key &
download JSON". It aims at the maker-volume prize, which counts only if the day's PnL is
positive and the day's hourly Sharpe ratio is above 1.

## Edge, stated plainly

1. **Quote around the mark, not the book.** The resting book follows the mark with a lag of
   seconds (recorded: a mark move predicts the next book move, correlation about 0.5; the
   reverse is about 0.15). Quotes centred on the mark are on the right side of that lag.
2. **Take only stale levels.** When a resting level sits more than 12 bps through the mark
   (fees are 1.2 bps taker), take exactly that level with a limit IOC.
3. **Inventory skew.** The quote centre shifts against the position, so fills work inventory
   back towards zero instead of adding to it.

## Risk limits (all configurable, all enforced in code before an order is signed)

| Limit | Default | What happens |
| --- | --- | --- |
| Quote size | 0.001 BTC | one lot per side |
| Inventory cap | 0.004 BTC | the adding side stops quoting |
| Fast-market pause | 60 bps move in ~36 s | only reduce-only quotes |
| Daily loss stop | 25 USDC | flatten, no new risk until the next UTC day |
| Profit lock | +10 USDC after 20:00 UTC | half size |
| End of day | 23:52 UTC | flatten before the daily reset |
| Action budget | 24 signed actions per minute | the loop waits |
| Dead man's switch | re-armed every 30 s, 90 s deadline | the venue cancels our orders if the bot dies |

## Pieces

| Piece | File | Job |
| --- | --- | --- |
| Market | `market.py` | public `/api/v1/info` read, exact Decimals |
| Strategy | `strategy.py` | pure function: book, position, day PnL → wanted quotes |
| Exchange | `exchange.py` | `LiveExchange` (official client) and `PaperExchange` (simulator) |
| Engine | `engine.py` | read → decide → reconcile → heartbeat; outage back-off; recovery first |
| Metrics | `metrics.py` | PnL and Sharpe exactly as the rules page defines them |
| Ops | `ops/` | watchdog, stop, status for 72 hours on one box |

## Rules it keeps

- Paper mode is the default. Live mode needs `--i-understand-this-signs-orders`.
- The key file is a configured path outside the repository; it is never read into logs.
- `recover_original()` runs before anything else when a request is pending.
- Money stays `Decimal` strings on the tick and step; nothing is rounded silently.

## Look

One accent (deep teal `#0F6B5C`, dark mode `#5FC2AE`), Newsreader for headings, IBM Plex Sans
for text, IBM Plex Mono for numbers. No gradients, glows or emoji.
