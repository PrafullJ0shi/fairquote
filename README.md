<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/banner-dark.png">
  <img alt="fairquote: a risk-limited market-making bot for the FairVenue testnet" src="docs/assets/banner-light.png">
</picture>

[![unit tests](https://img.shields.io/badge/unit_tests-22_passing-0F6B5C)](tests)
[![network](https://img.shields.io/badge/FairVenue-TESTNET_only-0F6B5C)](https://fairvenue.xyz/hackathon/rules)
[![python](https://img.shields.io/badge/python-3.11%2B-5B6066)](pyproject.toml)
[![license](https://img.shields.io/badge/license-MIT-5B6066)](LICENSE)

fairquote is a Python market-making bot for the **FairVenue Bot Building Hackathon**
(10–12 December 2026, UTC). It quotes BTCUSDC on the FairVenue native TESTNET (Arbitrum
Sepolia, mock USDC) through the official `fairvenue_schema6` client, centres its quotes on the
mark price, skews them against its inventory and stops itself before a bad day gets worse. The
target is the maker-volume prize, which counts only with positive PnL and an hourly Sharpe
ratio above 1 on the day.

Paper mode is the default: it trades a simulated account against the live public book and signs
nothing. Live mode needs a bot key from the Arena and an explicit flag.

Live page: https://prafullj0shi.github.io/fairquote/

## What it does

| Step | Every 3 seconds |
| --- | --- |
| Recover | resolves any signed request whose reply was lost, before anything else |
| Read | one signed account read: book, mark, balance, position, orders, fills |
| Decide | `strategy.decide()`: wanted bid and ask, a stale-level take, or flatten |
| Reconcile | cancels quotes that drifted 4+ ticks, places what is missing |
| Heartbeat | re-arms the dead man's switch (90 s) every 30 s |

| Risk limit | Default |
| --- | --- |
| Quote size / inventory cap | 0.001 / 0.004 BTC |
| Fast-market pause | mark moved 60 bps in about 36 s: reduce-only |
| Daily loss stop | −25 USDC: flatten, halt until the next UTC day |
| Profit lock | +10 USDC after 20:00 UTC: half size |
| End of day | flat from 23:52 UTC |
| Signed actions | at most 24 a minute |

Why quote around the mark: in recordings of the public book, a mark move predicts the next book
move (correlation 0.48) while the reverse is zero (0.00), and the book mid sat between −22 and
+17 bps from the mark in 80% of 143 snapshots.

![The resting book re-quotes in steps while the mark keeps moving](docs/assets/book-vs-mark.png) Details and the numbers behind them are in
[docs/BUG-TRACK.md](docs/BUG-TRACK.md) and [docs/STRATEGY.md](docs/STRATEGY.md).

## Paper run so far

First 25 minutes of paper trading on the live public book (5 December 2026, 14:17–14:42 UTC):
+4.20 mock USDC, 86 USDC maker and 1,475 USDC taker volume, 0 errors. Most of the gain came from
stale-level takes. Paper fills ignore the 1–3 s admission delay of a real order, so live takes
will find fewer stale levels; the paper number is an upper bound for that part.

## Install

Python 3.11 or newer. The same commands work in PowerShell on Windows (use
`.venv\Scripts\activate`).

```bash
git clone https://github.com/PrafullJ0shi/fairquote
cd fairquote
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
fairquote check                 # reads the public market; no key needed
fairquote paper --steps 40      # paper trading on the live book
```

For live trading also install the official client from a reviewed checkout of
[FairVenue/fairvenue-agent-kit](https://github.com/FairVenue/fairvenue-agent-kit):

```bash
pip install <agent-kit>/experimental/native-testnet
```

## Configure

Copy [`config.example.toml`](config.example.toml) to a folder outside the repository. The only
value you must set is `bot_key_path`: the JSON file from **Create API key & download JSON** in
the Arena's Hackathon tab, saved with `chmod 600`. The key is read by the official client; this
code never logs or prints it.

## Commands

| Command | What it does |
| --- | --- |
| `fairquote check -c CFG` | key file present and private, installation pins present, public market readable |
| `fairquote paper -c CFG` | simulated account on the live public book (default mode) |
| `fairquote live -c CFG --i-understand-this-signs-orders` | trades with the bot key |
| `fairquote report -c CFG [--paper]` | per-UTC-day PnL, hourly Sharpe, qualification, maker/taker volume |
| `fairquote record --out FILE` | records public snapshots every 10 s |
| `fairquote backtest FILE` | replays a recording through the same engine |
| `fairquote analyze FILE` | spread, mark gap, lag correlations for the testnet analysis |

## Running for 72 hours on free resources

One Linux box, `nohup` and a watchdog. The watchdog restarts the bot when it dies or when its
journal goes quiet for five minutes; the venue's dead man's switch cancels resting orders if the
bot is down. See [docs/RUNBOOK.md](docs/RUNBOOK.md).

```bash
setsid nohup ops/watchdog.sh live ~/.fairquote/fairquote.toml >/dev/null 2>&1 &
ops/status.sh live ~/.fairquote/state
```

## Repository

```
src/fairquote/   market, strategy, exchange (live + paper), engine, metrics, CLI
tests/           strategy limits, Sharpe formula, paper fills, outage/restart behaviour
ops/             watchdog.sh, stop.sh, status.sh
docs/            runbook, strategy, testnet analysis, roadmap, project page
```

## Limits

- Testnet only. Tokens have no value; nothing here touches mainnet.
- The paper simulator cannot see other bots' orders, so paper fills are a lower bound and paper
  PnL is a check that the limits work, not a forecast.
- Positive PnL and Sharpe above 1 are aims, not promises.

## Roadmap and changes

[docs/ROADMAP.md](docs/ROADMAP.md) · [CHANGELOG.md](CHANGELOG.md) · [DESIGN.md](DESIGN.md)

Built by Prafull Joshi with AI-assisted coding. Not affiliated with FairVenue.
