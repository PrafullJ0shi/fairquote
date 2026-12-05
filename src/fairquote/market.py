"""Public FairVenue TESTNET market data: POST /api/v1/info {"type": "native_market"}.

No key, no signing. Prices stay exact Decimals parsed from the server's strings.
"""
from __future__ import annotations

import json
import urllib.request
from dataclasses import dataclass
from decimal import Decimal

DEFAULT_API = "https://app.fairvenue.xyz/"


@dataclass(frozen=True)
class Book:
    at_ms: int
    mark: Decimal | None
    bids: tuple[tuple[Decimal, Decimal], ...]
    asks: tuple[tuple[Decimal, Decimal], ...]
    tick: Decimal
    step: Decimal
    admission_open: bool
    reasons: tuple[str, ...] = ()

    @property
    def best_bid(self) -> Decimal | None:
        return self.bids[0][0] if self.bids else None

    @property
    def best_ask(self) -> Decimal | None:
        return self.asks[0][0] if self.asks else None

    @property
    def mid(self) -> Decimal | None:
        if self.best_bid is not None and self.best_ask is not None:
            return (self.best_bid + self.best_ask) / 2
        return self.mark

    @property
    def fair(self) -> Decimal | None:
        """Reference price for quoting: the mark when known, else the book mid."""
        return self.mark if self.mark is not None else self.mid


def _levels(rows) -> tuple[tuple[Decimal, Decimal], ...]:
    return tuple((Decimal(r["price"]), Decimal(r["quantity"])) for r in rows)


def parse_market(raw: dict) -> Book:
    rules = raw["market_rules"]
    adm = raw.get("admission") or {}
    mark = raw.get("mark_price")
    return Book(
        at_ms=int(raw.get("protocol_time_ms") or raw.get("mark_observed_at_ms") or 0),
        mark=Decimal(mark) if mark else None,
        bids=_levels(raw.get("bids") or []),
        asks=_levels(raw.get("asks") or []),
        tick=Decimal(rules["tick_size"]),
        step=Decimal(rules["step_size"]),
        admission_open=bool(adm.get("open")),
        reasons=tuple(adm.get("reasons") or ()),
    )


def fetch_raw(api_url: str = DEFAULT_API, timeout: float = 10.0) -> dict:
    req = urllib.request.Request(
        api_url.rstrip("/") + "/api/v1/info",
        data=json.dumps({"type": "native_market"}).encode(),
        headers={"content-type": "application/json", "user-agent": "fairquote/0.1"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode(), parse_float=str)


def fetch_book(api_url: str = DEFAULT_API, timeout: float = 10.0) -> Book:
    return parse_market(fetch_raw(api_url, timeout))
