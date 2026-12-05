"""fairquote command line.

  fairquote check   [-c CONFIG]            config, key file presence and public market read
  fairquote paper   [-c CONFIG] [--steps N] paper trading on the live public book (default mode)
  fairquote live    -c CONFIG --i-understand-this-signs-orders
  fairquote record  [--out FILE] [--every S]
  fairquote backtest FILE [-c CONFIG]
  fairquote report  [-c CONFIG] [--paper]
  fairquote analyze FILE                   testnet analysis of recorded snapshots
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import stat
import sys
from pathlib import Path

from . import __version__
from .config import load
from .journal import Journal
from .market import fetch_book
from .metrics import day_report, volume_by_day


def _check(cfg) -> int:
    ok = True
    print(f"fairquote {__version__}")
    for label, path in (("bot key", cfg.bot_key_path), ("installation pins", cfg.installation_path)):
        if path.exists():
            mode = stat.S_IMODE(path.stat().st_mode)
            flag = "ok" if mode & 0o077 == 0 else f"too open ({oct(mode)}), run chmod 600"
            ok &= mode & 0o077 == 0
            print(f"  {label:18} {path}  present, {flag}")
        else:
            ok = False
            print(f"  {label:18} {path}  MISSING")
    try:
        b = fetch_book(cfg.api_url)
        print(f"  public market      mark {b.mark}  bid {b.best_bid}  ask {b.best_ask}  "
              f"tick {b.tick}  step {b.step}  admission {'open' if b.admission_open else b.reasons}")
    except Exception as exc:
        ok = False
        print(f"  public market      unreachable: {type(exc).__name__}")
    return 0 if ok else 1


async def _paper(cfg, steps: int) -> None:
    from .engine import Engine
    from .exchange import PaperExchange
    ex = PaperExchange(lambda: fetch_book(cfg.api_url), cfg.paper_wallet)
    eng = Engine(cfg, ex, Journal(cfg.state_dir, "paper"), live=False)
    eng.install_signals()
    await eng.run(max_steps=steps)


async def _live(cfg) -> None:
    from .engine import Engine
    from .exchange import LiveExchange
    ex = LiveExchange(cfg)
    eng = Engine(cfg, ex, Journal(cfg.state_dir, "live"), live=True)
    eng.install_signals()
    await eng.run()


def _report(cfg, paper: bool) -> None:
    rows = Journal(cfg.state_dir, "paper" if paper else "live").read()
    samples = [(r.get("at", r["t"]), float(r["equity"])) for r in rows if r["kind"] == "equity"]
    fills = [r for r in rows if r["kind"] == "fill"]
    print(json.dumps({"days": day_report(samples), "volume": volume_by_day(fills),
                      "places": sum(r["kind"] == "place" for r in rows),
                      "errors": sum(r["kind"] == "error" for r in rows)}, indent=1))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="fairquote", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("check", "paper", "live", "report", "backtest"):
        sp = sub.add_parser(name)
        sp.add_argument("-c", "--config", default=os.environ.get("FAIRQUOTE_CONFIG"))
        if name == "paper":
            sp.add_argument("--steps", type=int, default=0)
        if name == "live":
            sp.add_argument("--i-understand-this-signs-orders", dest="confirm", action="store_true")
        if name == "report":
            sp.add_argument("--paper", action="store_true")
        if name == "backtest":
            sp.add_argument("file")
            sp.add_argument("--out", default="backtest-out")
    an = sub.add_parser("analyze")
    an.add_argument("file")
    rec = sub.add_parser("record")
    rec.add_argument("--out", default="market.jsonl")
    rec.add_argument("--every", type=float, default=10.0)
    rec.add_argument("--limit", type=int, default=0)
    a = ap.parse_args(argv)

    if a.cmd == "record":
        from .recorder import record
        record(Path(a.out), a.every, limit=a.limit)
        return 0
    if a.cmd == "analyze":
        from .analyze import analyze
        print(json.dumps(analyze(Path(a.file)), indent=1))
        return 0
    cfg = load(a.config)
    if a.cmd == "check":
        return _check(cfg)
    if a.cmd == "paper":
        asyncio.run(_paper(cfg, a.steps))
    elif a.cmd == "live":
        if not a.confirm:
            print("live mode signs real TESTNET orders with your bot key; add "
                  "--i-understand-this-signs-orders", file=sys.stderr)
            return 2
        asyncio.run(_live(cfg))
    elif a.cmd == "report":
        _report(cfg, a.paper)
    elif a.cmd == "backtest":
        from .backtest import run_backtest
        print(json.dumps(asyncio.run(run_backtest(Path(a.file), cfg, Path(a.out))), indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
