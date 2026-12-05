"""Scoring the way the FairVenue rules page defines it.

PnL: change in account equity during one UTC day. Sharpe: mean of the day's hourly returns
divided by their standard deviation, times sqrt(8760), no risk-free rate; it needs all 24 hourly
returns and non-zero variance.
"""
from __future__ import annotations

import math
from collections import defaultdict
from datetime import UTC, datetime


def utc(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000, tz=UTC)


def hourly_closes(samples: list[tuple[int, float]]) -> dict[str, list[float | None]]:
    """samples: (ms, equity). Returns day -> 25 equity marks (start of day + 24 hour closes)."""
    by_hour: dict[tuple[str, int], float] = {}
    first: dict[str, float] = {}
    for ms, eq in sorted(samples):
        d = utc(ms)
        day = d.strftime("%Y-%m-%d")
        first.setdefault(day, eq)
        by_hour[(day, d.hour)] = eq  # last sample in the hour is the close
    out: dict[str, list[float | None]] = {}
    for day, start in first.items():
        marks: list[float | None] = [start]
        for h in range(24):
            marks.append(by_hour.get((day, h)))
        out[day] = marks
    return out


def sharpe(returns: list[float]) -> float | None:
    if len(returns) < 2:
        return None
    m = sum(returns) / len(returns)
    var = sum((x - m) ** 2 for x in returns) / (len(returns) - 1)
    if var <= 0:
        return None
    return m / math.sqrt(var) * math.sqrt(8760)


def day_report(samples: list[tuple[int, float]]) -> list[dict]:
    rows = []
    for day, marks in hourly_closes(samples).items():
        filled, last = [], marks[0]
        for v in marks:
            last = v if v is not None else last
            filled.append(last)
        rets = [(b - a) / a for a, b in zip(filled, filled[1:], strict=False) if a]
        complete = all(v is not None for v in marks[1:])
        s = sharpe(rets)
        pnl = filled[-1] - filled[0]
        rows.append({"day": day, "pnl": round(pnl, 4), "hours_seen": sum(v is not None for v in marks[1:]),
                     "sharpe": None if s is None else round(s, 3),
                     "qualifies": bool(complete and s is not None and s > 1 and pnl > 0)})
    return rows


def volume_by_day(fills: list[dict]) -> dict[str, dict[str, float]]:
    vol: dict[str, dict[str, float]] = defaultdict(lambda: {"maker": 0.0, "taker": 0.0})
    for f in fills:
        day = utc(int(f["at_ms"])).strftime("%Y-%m-%d")
        vol[day][f["role"]] += float(f["price"]) * float(f["quantity"])
    return dict(vol)
