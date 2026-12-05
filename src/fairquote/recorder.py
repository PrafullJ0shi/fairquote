"""Record public market snapshots to JSON lines for backtests and testnet analysis."""
from __future__ import annotations

import json
import random
import time
from pathlib import Path

from .market import DEFAULT_API, fetch_raw


def record(out: Path, every_s: float = 10.0, api_url: str = DEFAULT_API, limit: int = 0) -> int:
    out.parent.mkdir(parents=True, exist_ok=True)
    n, backoff = 0, every_s
    while limit == 0 or n < limit:
        t0 = time.time()
        try:
            raw = fetch_raw(api_url)
            row = {
                "t": int(t0 * 1000),
                "protocol_time_ms": raw.get("protocol_time_ms"),
                "mark": raw.get("mark_price"),
                "mark_at": raw.get("mark_observed_at_ms"),
                "admission": raw.get("admission"),
                "batch": raw.get("batch"),
                "bids": raw.get("bids"),
                "asks": raw.get("asks"),
                "last_trade": (raw.get("trades") or [None])[0],
            }
            backoff = every_s
        except Exception as exc:  # network or server error: log and back off with jitter
            row = {"t": int(t0 * 1000), "error": type(exc).__name__, "detail": str(exc)[:200]}
            backoff = min(backoff * 2, 300.0)
        with out.open("a") as fh:
            fh.write(json.dumps(row) + "\n")
        n += 1
        time.sleep(max(0.0, backoff + random.uniform(0, 1) - (time.time() - t0)))
    return n
