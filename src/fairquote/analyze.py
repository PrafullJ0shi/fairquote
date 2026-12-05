"""Testnet analysis from recorded public snapshots: how the resting book tracks the mark.

Outputs the numbers behind docs/BUG-TRACK.md: spread, mid-to-mark gap, mark volatility,
mark age, and whether book moves follow mark moves (lag) or lead them.
"""
from __future__ import annotations

import json
import math
import statistics as st
from pathlib import Path


def _corr(x: list[float], y: list[float]) -> float:
    mx, my = sum(x) / len(x), sum(y) / len(y)
    num = sum((a - mx) * (b - my) for a, b in zip(x, y, strict=True))
    den = math.sqrt(sum((a - mx) ** 2 for a in x) * sum((b - my) ** 2 for b in y))
    return num / den if den else 0.0


def _q(xs: list[float], q: float) -> float:
    s = sorted(xs)
    return s[min(len(s) - 1, int(q * len(s)))]


def analyze(path: Path) -> dict:
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    errors = [r for r in rows if "error" in r]
    ok = [r for r in rows if r.get("mark") and r.get("bids") and r.get("asks")]
    closed = [r for r in rows if r.get("admission") and not r["admission"].get("open")]
    if len(ok) < 10:
        return {"snapshots": len(ok), "note": "need at least 10 snapshots"}
    mark = [float(r["mark"]) for r in ok]
    bid = [float(r["bids"][0]["price"]) for r in ok]
    ask = [float(r["asks"][0]["price"]) for r in ok]
    mid = [(b + a) / 2 for b, a in zip(bid, ask, strict=True)]
    spread = [(a - b) / m * 1e4 for b, a, m in zip(bid, ask, mark, strict=True)]
    gap = [(x - m) / m * 1e4 for x, m in zip(mid, mark, strict=True)]
    through = sum(1 for a, b, m in zip(ask, bid, mark, strict=True) if a < m * (1 - 12e-4) or b > m * (1 + 12e-4))
    dmark = [(b - a) / a * 1e4 for a, b in zip(mark, mark[1:], strict=False)]
    dmid = [(b - a) / a * 1e4 for a, b in zip(mid, mid[1:], strict=False)]
    age = [int(r["protocol_time_ms"]) - int(r["mark_at"]) for r in ok if r.get("mark_at") and r.get("protocol_time_ms")]
    trades = {(r.get("last_trade") or {}).get("trade_id") for r in ok} - {None}
    span_h = (ok[-1]["t"] - ok[0]["t"]) / 3.6e6
    return {
        "snapshots": len(ok), "errors": len(errors), "admission_closed_snapshots": len(closed),
        "hours": round(span_h, 2),
        "spread_bps_median": round(st.median(spread), 2),
        "mid_minus_mark_bps_p10_p50_p90": [round(_q(gap, 0.1), 1), round(st.median(gap), 1), round(_q(gap, 0.9), 1)],
        "abs_gap_bps_max": round(max(map(abs, gap)), 1),
        "snapshots_with_a_level_12bps_through_mark": through,
        "mark_move_bps_per_snapshot_sd": round(st.pstdev(dmark), 2),
        "mark_age_ms_median": int(st.median(age)) if age else None,
        "corr_mark_move_then_mid_move": round(_corr(dmark[:-1], dmid[1:]), 3),
        "corr_mid_move_then_mark_move": round(_corr(dmid[:-1], dmark[1:]), 3),
        "distinct_last_trade_ids": len(trades),
    }
