"""Engine behaviour against a fake exchange: outages, lost replies, restarts, heartbeats."""
import asyncio
from decimal import Decimal as D

from fairquote.config import Config
from fairquote.engine import Engine
from fairquote.exchange import OpenOrder, State
from fairquote.journal import Journal
from fairquote.market import Book


class Err(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


class FakeEx:
    def __init__(self, script=()):
        self.script = list(script)    # per read: None (ok) or an error code to raise
        self.orders: dict[str, OpenOrder] = {}
        self.placed, self.cancelled, self.heartbeats, self.recovers = [], [], [], 0
        self.pending_original = False
        self.n = 0

    async def recover(self):
        if self.pending_original:
            self.recovers += 1
            self.pending_original = False

    async def read(self):
        code = self.script.pop(0) if self.script else None
        if code:
            raise Err(code)
        b = Book(1, D(43000), ((D(42990), D(1)),), ((D(43010), D(1)),), D("0.1"), D("0.001"), True)
        return State(b, D(0), None, D(10000), list(self.orders.values()))

    async def place(self, q):
        self.n += 1
        oid = f"o{self.n}"
        self.orders[oid] = OpenOrder(oid, q.side, q.price, q.qty, q.reduce_only)
        self.placed.append(q)
        return oid

    async def cancel(self, oid):
        self.cancelled.append(oid)
        self.orders.pop(oid, None)

    async def flatten(self, pos):
        pass

    async def heartbeat(self, deadline_ms):
        self.heartbeats.append(deadline_ms)

    async def kill_all(self):
        self.orders.clear()

    def close(self):
        pass


async def nosleep(_):
    return None


def cfg(tmp_path):
    c = Config()
    c.state_dir = tmp_path
    return c


def test_steady_state_does_not_churn(tmp_path):
    ex = FakeEx()
    eng = Engine(cfg(tmp_path), ex, Journal(tmp_path, "t"), live=True, clock=lambda: 1796860800.0, sleep=nosleep)
    asyncio.run(eng.run(max_steps=5))
    assert len(ex.placed) == 2 and ex.cancelled == []      # one bid, one ask, kept
    assert len(ex.heartbeats) == 1                          # armed once (clock frozen)


def test_outage_places_nothing_and_backs_off(tmp_path):
    ex = FakeEx(["unavailable", "admission_closed", "unavailable"])
    eng = Engine(cfg(tmp_path), ex, Journal(tmp_path, "t"), live=True, clock=lambda: 1796860800.0, sleep=nosleep)
    asyncio.run(eng.run(max_steps=3))
    assert ex.placed == [] and eng.backoff > eng.cfg.loop_seconds
    asyncio.run(Engine(cfg(tmp_path), ex, Journal(tmp_path, "t"), live=True,
                       clock=lambda: 1796860800.0, sleep=nosleep).run(max_steps=1))
    assert len(ex.placed) == 2                               # resumes on fresh open admission


def test_lost_reply_is_recovered_before_anything_else(tmp_path):
    ex = FakeEx()
    ex.pending_original = True
    eng = Engine(cfg(tmp_path), ex, Journal(tmp_path, "t"), live=True, clock=lambda: 1796860800.0, sleep=nosleep)
    asyncio.run(eng.run(max_steps=1))
    assert ex.recovers == 1


def test_restart_keeps_day_start_and_no_duplicate_quotes(tmp_path):
    ex = FakeEx()
    def clock():
        return 1796860800.0
    asyncio.run(Engine(cfg(tmp_path), ex, Journal(tmp_path, "t"), live=False, clock=clock, sleep=nosleep).run(max_steps=2))
    kept = dict(ex.orders)
    ex2 = FakeEx()
    ex2.orders = kept                                        # same account, orders still resting
    asyncio.run(Engine(cfg(tmp_path), ex2, Journal(tmp_path, "t"), live=False, clock=clock, sleep=nosleep).run(max_steps=2))
    assert ex2.placed == []
    assert (tmp_path / "days-paper.json").exists()
