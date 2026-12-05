"""The trading loop: read, decide, reconcile, heartbeat. Survives outages and restarts."""
from __future__ import annotations

import asyncio
import json
import random
import signal
import time
from collections import deque
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from .config import Config
from .exchange import OpenOrder, State
from .journal import Journal
from .strategy import Decision, Quote, decide

MAINTENANCE = {"unavailable", "admission_closed", "rate_limited", "clock_ahead",
               "context_changed", "response_invalid"}


def err_code(exc: BaseException) -> str:
    return str(getattr(exc, "code", None) or type(exc).__name__)


class DayBook:
    """Start-of-day equity and halt flag per UTC day, persisted so a restart keeps them."""

    def __init__(self, path: Path):
        self.path = path
        self.data = json.loads(path.read_text()) if path.exists() else {}

    def start_equity(self, day: str, equity: Decimal) -> Decimal:
        if day not in self.data:
            self.data[day] = {"start": format(equity, "f"), "halted": False}
            self._save()
        return Decimal(self.data[day]["start"])

    def halted(self, day: str) -> bool:
        return bool(self.data.get(day, {}).get("halted"))

    def halt(self, day: str) -> None:
        self.data.setdefault(day, {"start": "0"})["halted"] = True
        self._save()

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, indent=1))
        tmp.replace(self.path)


class Engine:
    def __init__(self, cfg: Config, exchange, journal: Journal, live: bool,
                 clock=time.time, sleep=asyncio.sleep):
        self.cfg, self.ex, self.j, self.live = cfg, exchange, journal, live
        self.clock, self.sleep = clock, sleep
        self.days = DayBook(cfg.state_dir / ("days-live.json" if live else "days-paper.json"))
        self.fair_history: deque[Decimal] = deque(maxlen=max(2, cfg.params.vol_window))
        self.actions: deque[float] = deque()
        self.last_heartbeat = 0.0
        self.backoff = cfg.loop_seconds
        self.stopping = False
        self.last_sample_minute = -1
        self.seen_fills: set[tuple] = set()

    # ---- helpers -------------------------------------------------------------------------
    def _budget(self) -> bool:
        now = self.clock()
        while self.actions and now - self.actions[0] > 60:
            self.actions.popleft()
        return len(self.actions) < self.cfg.risk.max_actions_per_min

    def _spend(self) -> None:
        self.actions.append(self.clock())

    @staticmethod
    def _matches(o: OpenOrder, q: Quote, tick: Decimal, ticks: int) -> bool:
        return (o.side == q.side and o.price is not None and o.reduce_only == q.reduce_only
                and abs(o.price - q.price) < tick * ticks
                and (o.remaining is None or o.remaining <= q.qty))

    # ---- one iteration -------------------------------------------------------------------
    async def step(self) -> Decision:
        await self.ex.recover()
        st: State = await self.ex.read()
        now = datetime.fromtimestamp(self.clock(), tz=UTC)
        day = now.strftime("%Y-%m-%d")
        minute = now.hour * 60 + now.minute
        equity = st.equity
        start = self.days.start_equity(day, equity)
        day_pnl = equity - start
        for f in st.fills:
            key = (f.get("at_ms"), f.get("order_id"), f.get("side"), f.get("price"), f.get("quantity"))
            if key not in self.seen_fills:
                self.seen_fills.add(key)
                self.j.write("fill", **{k: f.get(k) for k in
                                        ("at_ms", "role", "side", "price", "quantity", "fee")})
        fair = st.book.fair
        if fair is not None:
            self.fair_history.append(fair)
        if minute != self.last_sample_minute:
            self.last_sample_minute = minute
            self.j.write("equity", at=int(self.clock() * 1000), day=day, equity=equity, day_pnl=day_pnl, position=st.position,
                         mark=st.book.mark, bid=st.book.best_bid, ask=st.book.best_ask,
                         open_orders=len(st.orders), fills=len(st.fills))
        d = decide(st.book, st.position, day_pnl, minute, list(self.fair_history),
                   self.cfg.params, self.cfg.risk, self.days.halted(day))
        if d.halt and not self.days.halted(day):
            self.days.halt(day)
            self.j.write("halt", day=day, day_pnl=day_pnl)
        await self._reconcile(st, d)
        await self._heartbeat()
        return d

    async def _reconcile(self, st: State, d: Decision) -> None:
        tick, ticks = st.book.tick, self.cfg.params.requote_ticks
        if d.flatten:
            for o in st.orders:
                if self._budget():
                    await self.ex.cancel(o.order_id)
                    self._spend()
            if self._budget():
                await self.ex.flatten(st.position)
                self._spend()
                self.j.write("flatten", position=st.position, reason=d.reason)
            return
        keep: set[str] = set()
        wanted = list(d.quotes)
        pending = [o for o in st.orders if o.price is None]
        for q in list(wanted):
            if q.ioc:
                continue
            hit = next((o for o in st.orders if o.order_id not in keep
                        and self._matches(o, q, tick, ticks)), None)
            if hit:
                keep.add(hit.order_id)
                wanted.remove(q)
        for o in st.orders:
            if o.order_id in keep or o.price is None:
                continue
            if not self._budget():
                return
            await self.ex.cancel(o.order_id)
            self._spend()
            self.j.write("cancel", order_id=o.order_id, side=o.side, price=o.price)
        if pending:
            return  # a FairLag-held order is still landing; look again next loop
        for q in wanted:
            if not self._budget():
                return
            try:
                oid = await self.ex.place(q)
                self.j.write("place", order_id=oid, side=q.side, price=q.price, qty=q.qty,
                             reduce_only=q.reduce_only, reason=d.reason)
            except Exception as exc:  # a refused post-only quote is normal in a fast book
                self.j.write("place_refused", side=q.side, price=q.price, code=err_code(exc))
                if err_code(exc) in MAINTENANCE or err_code(exc) == "outcome_unknown":
                    raise
            self._spend()

    async def _heartbeat(self) -> None:
        if not self.live:
            return
        now = self.clock()
        if now - self.last_heartbeat >= self.cfg.heartbeat_seconds / 3:
            await self.ex.heartbeat(int((now + self.cfg.heartbeat_seconds) * 1000))
            self.last_heartbeat = now

    # ---- the loop ------------------------------------------------------------------------
    async def run(self, max_steps: int = 0) -> None:
        steps = 0
        self.j.write("start", live=self.live, params=vars(self.cfg.params), risk=vars(self.cfg.risk))
        while not self.stopping and (max_steps == 0 or steps < max_steps):
            steps += 1
            try:
                d = await self.step()
                self.backoff = self.cfg.loop_seconds
                if d.reason != "quote":
                    self.j.write("state", reason=d.reason)
            except Exception as exc:
                code = err_code(exc)
                self.j.write("error", code=code, detail=str(exc)[:160])
                # Maintenance or outage: stop submitting, back off read-only with jitter.
                if code == "outcome_unknown":
                    self.backoff = self.cfg.loop_seconds  # recover_original() runs first next step
                else:
                    self.backoff = min(self.backoff * 2, 120.0)
            await self.sleep(self.backoff + random.uniform(0, 0.5))
        await self.shutdown()

    async def shutdown(self) -> None:
        if self.live and hasattr(self.ex, "kill_all"):
            try:
                await self.ex.kill_all()
            except Exception as exc:
                self.j.write("error", code=err_code(exc), detail="kill_all on shutdown")
        self.j.write("stop")
        self.ex.close()

    def install_signals(self) -> None:
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(sig, lambda: setattr(self, "stopping", True))
