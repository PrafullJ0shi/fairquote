"""Replay recorded public snapshots through the same engine and paper exchange."""
from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

from .config import Config
from .engine import Engine
from .exchange import PaperExchange
from .journal import Journal
from .market import Book
from .metrics import day_report, volume_by_day


def load_books(path: Path, tick=Decimal("0.1"), step=Decimal("0.001")) -> list[Book]:
    books = []
    for line in path.read_text().splitlines():
        r = json.loads(line)
        if "error" in r or not r.get("mark"):
            continue
        def lv(rows):
            return tuple((Decimal(x["price"]), Decimal(x["quantity"])) for x in rows or [])
        adm = r.get("admission") or {}
        books.append(Book(int(r["t"]), Decimal(r["mark"]), lv(r.get("bids")), lv(r.get("asks")),
                          tick, step, bool(adm.get("open", True)), tuple(adm.get("reasons") or ())))
    return books


async def _noop(_s):
    return None


async def run_backtest(path: Path, cfg: Config, out_dir: Path) -> dict:
    books = load_books(path)
    if not books:
        raise SystemExit("no usable snapshots in " + str(path))
    it = iter(books)
    cur = {"b": books[0]}

    def nxt() -> Book:
        cur["b"] = next(it)
        return cur["b"]

    ex = PaperExchange(nxt, cfg.paper_wallet)
    j = Journal(out_dir, "backtest")
    j.path.write_text("")
    eng = Engine(cfg, ex, j, live=False, clock=lambda: cur["b"].at_ms / 1000, sleep=_noop)
    try:
        await eng.run(max_steps=len(books) - 1)
    except StopIteration:
        pass
    samples = [(r["at"], float(r["equity"])) for r in j.read() if r["kind"] == "equity"]
    return {"snapshots": len(books), "fills": len(ex.fills), "position": str(ex.position),
            "days": day_report(samples), "volume": volume_by_day(ex.fills)}

