"""Two exchanges with one interface: the live FairVenue TESTNET client and a paper simulator.

The paper exchange is the default. It never signs anything; it fills resting quotes only when
the public book trades through them, and charges the fixed maker fee.
"""
from __future__ import annotations

import itertools
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from .market import Book
from .strategy import Quote

MAKER_FEE = Decimal("0.00003")
TAKER_FEE = Decimal("0.00012")
OPEN = ("pending", "resting", "partially_filled")


@dataclass
class OpenOrder:
    order_id: str
    side: str
    price: Decimal | None
    remaining: Decimal | None
    reduce_only: bool = False


@dataclass
class State:
    book: Book
    position: Decimal
    entry: Decimal | None
    wallet: Decimal
    orders: list[OpenOrder]
    fills: list[dict] = field(default_factory=list)
    admission_open: bool = True
    reasons: tuple[str, ...] = ()

    @property
    def equity(self) -> Decimal:
        mark = self.book.fair
        if self.position == 0 or self.entry is None or mark is None:
            return self.wallet
        return self.wallet + self.position * (mark - self.entry)


def order_dict(q: Quote) -> dict[str, Any]:
    return {"symbol": "BTCUSDC", "side": q.side, "order_type": "LIMIT",
            "time_in_force": "IOC" if q.ioc else "GTC",
            "price": format(q.price, "f"), "quantity": format(q.qty, "f"),
            "reduce_only": q.reduce_only, "post_only": not q.ioc}


class PaperExchange:
    """Simulated account on top of a stream of public books (live or recorded)."""

    def __init__(self, books: Callable[[], Book], wallet: Decimal = Decimal(10000)):
        self._books = books
        self.wallet = wallet
        self.position = Decimal(0)
        self.entry: Decimal | None = None
        self.orders: dict[str, OpenOrder] = {}
        self.fills: list[dict] = []
        self._ids = itertools.count(1)
        self.book: Book | None = None
        self.now_ms: int = 0

    def _fill(self, side: str, price: Decimal, qty: Decimal, role: str) -> None:
        fee = price * qty * (MAKER_FEE if role == "maker" else TAKER_FEE)
        signed = qty if side == "BUY" else -qty
        new = self.position + signed
        if self.position == 0 or (self.position > 0) == (signed > 0):
            # opening or adding: average the entry
            base = abs(self.position) * (self.entry or price) + qty * price
            self.entry = base / abs(new)
        else:
            closed = min(abs(signed), abs(self.position))
            direction = 1 if self.position > 0 else -1
            self.wallet += closed * (price - (self.entry or price)) * direction
            if new == 0:
                self.entry = None
            elif (new > 0) != (self.position > 0):
                self.entry = price
        self.position = new
        self.wallet -= fee
        self.fills.append({"at_ms": self.now_ms, "role": role, "side": side,
                           "price": str(price), "quantity": str(qty), "fee": str(fee)})

    def _match(self, book: Book) -> None:
        for oid, o in list(self.orders.items()):
            assert o.price is not None and o.remaining is not None
            crossed = (o.side == "BUY" and book.best_ask is not None and book.best_ask <= o.price) or \
                      (o.side == "SELL" and book.best_bid is not None and book.best_bid >= o.price)
            if crossed:
                self._fill(o.side, o.price, o.remaining, "maker")
                del self.orders[oid]

    async def read(self) -> State:
        book = self._books()
        self.now_ms = book.at_ms or int(time.time() * 1000)
        self._match(book)
        self.book = book
        return State(book, self.position, self.entry, self.wallet, list(self.orders.values()),
                     list(self.fills), book.admission_open, book.reasons)

    async def place(self, q: Quote) -> str:
        b = self.book
        if q.ioc:
            best = None if b is None else (b.best_ask if q.side == "BUY" else b.best_bid)
            if best is not None and ((q.side == "BUY" and best <= q.price) or (q.side == "SELL" and best >= q.price)):
                self._fill(q.side, best, q.qty, "taker")
            return f"paper-ioc-{next(self._ids)}"
        if b is not None and ((q.side == "BUY" and b.best_ask is not None and q.price >= b.best_ask)
                              or (q.side == "SELL" and b.best_bid is not None and q.price <= b.best_bid)):
            raise RuntimeError("post_only_would_take")
        oid = f"paper-{next(self._ids)}"
        self.orders[oid] = OpenOrder(oid, q.side, q.price, q.qty, q.reduce_only)
        return oid

    async def cancel(self, order_id: str) -> None:
        self.orders.pop(order_id, None)

    async def flatten(self, position: Decimal) -> None:
        b = self.book
        if position == 0 or b is None:
            return
        side = "SELL" if position > 0 else "BUY"
        px = b.best_bid if side == "SELL" else b.best_ask
        if px is None:
            px = b.fair
        assert px is not None
        self._fill(side, px, abs(position), "taker")

    async def heartbeat(self, deadline_ms: int) -> None:
        return None

    async def recover(self) -> None:
        return None

    def close(self) -> None:
        return None


class LiveExchange:
    """FairVenue native TESTNET through fairvenue_schema6.NativeTestnetClient.

    The bot key file stays where the user saved it; only its path is configured. Nothing here
    logs or returns key material, signatures or signed envelopes.
    """

    def __init__(self, cfg):
        from fairvenue_schema6 import NativeTestnetClient, load_native_testnet_installation

        installed = load_native_testnet_installation(
            str(cfg.installation_path), expected_sha256=cfg.installation_sha256)
        cfg.continuity_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        custody = cfg.continuity_dir / "original.sqlite"
        self.client = NativeTestnetClient.from_credentials(
            str(cfg.bot_key_path), policy=installed.policy, approved_api_url=installed.api_url,
            custody_path=str(custody), initialize=not custody.exists())
        self._tick_step: tuple[Decimal, Decimal] | None = None

    async def recover(self) -> None:
        if self.client.has_pending_request():
            await self.client.recover_original()

    async def read(self) -> State:
        res = await self.client.account()
        v, ctx = res["view"], res["context"] or {}
        m = v["market"]
        def lv(rows):
            return tuple((Decimal(r["price"]), Decimal(r["quantity"])) for r in rows)
        adm = ctx.get("admission") or {"open": v["admission"] == "open", "reasons": []}
        book = Book(at_ms=int(v["observed_at_ms"]),
                    mark=Decimal(m["mark_price"]) if m["mark_price"] is not None else None,
                    bids=lv(m["bids"]), asks=lv(m["asks"]),
                    tick=Decimal(m["tick_size"]), step=Decimal(m["step_size"]),
                    admission_open=bool(adm["open"]), reasons=tuple(adm.get("reasons") or ()))
        acc = v["account"] or {}
        pos = Decimal(acc.get("position_quantity") or "0")
        entry = acc.get("position_entry_price")
        orders = [OpenOrder(o["order_id"], o.get("side", "?"),
                            Decimal(o["price"]) if o.get("price") else None,
                            Decimal(o["remaining"]) if o.get("remaining") else None,
                            bool(o.get("reduce_only")))
                  for o in v["orders"] if o["status"] in OPEN]
        return State(book, pos, Decimal(entry) if entry else None,
                     Decimal(acc.get("wallet_balance") or "0"), orders, list(v["fills"]),
                     book.admission_open, book.reasons)

    async def place(self, q: Quote) -> str:
        res = await self.client.submit({"type": "place", "order": order_dict(q)},
                                       lifetime_ms=30_000 if q.ioc else 60 * 60 * 1000)
        status = res["recovery"]["status"]
        if status != "accepted":
            raise RuntimeError(f"order_{status}")
        return res["ack"]["order_id"]

    async def cancel(self, order_id: str) -> None:
        await self.client.submit({"type": "cancel", "order_id": order_id}, lifetime_ms=30_000)

    async def flatten(self, position: Decimal) -> None:
        if position == 0:
            return
        order = {"symbol": "BTCUSDC", "side": "SELL" if position > 0 else "BUY",
                 "order_type": "MARKET", "time_in_force": "IOC", "price": None,
                 "quantity": format(abs(position), "f"), "reduce_only": True,
                 "post_only": False, "max_slippage_bps": 30}
        await self.client.submit({"type": "place", "order": order}, lifetime_ms=30_000)

    async def heartbeat(self, deadline_ms: int) -> None:
        await self.client.submit({"type": "dead_man_switch", "deadline_ms": str(deadline_ms)},
                                 lifetime_ms=30_000)

    async def kill_all(self) -> None:
        await self.client.submit({"type": "kill_all"}, lifetime_ms=30_000)

    def close(self) -> None:
        self.client.close()
