"""Inventory-skewed post-only market making around the FairVenue mark.

Pure functions only: given a book, the position and the day's PnL, return the quotes the bot
wants resting. The engine turns the difference between wanted and resting orders into cancels
and places. Everything is Decimal and snapped to the market's tick and step.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal

from .market import Book

BPS = Decimal("0.0001")


@dataclass(frozen=True)
class Params:
    order_qty: Decimal = Decimal("0.001")      # BTC per quote
    max_position: Decimal = Decimal("0.004")   # absolute BTC inventory cap
    half_spread_bps: Decimal = Decimal(5)    # distance of each quote from fair value
    skew_bps: Decimal = Decimal(6)           # fair-value shift at full inventory
    vol_window: int = 12                       # samples used for the move filter
    vol_pause_bps: Decimal = Decimal(30)     # pause quoting when fair moved more than this
    requote_ticks: int = 4                     # replace a quote that drifted this far
    take_edge_bps: Decimal = Decimal("12")     # take a stale level this far through the mark (0 = off)


@dataclass(frozen=True)
class Risk:
    max_daily_loss: Decimal = Decimal(25)    # USDC; flatten and stop for the UTC day
    lock_profit: Decimal = Decimal(10)       # USDC; above this after lock_hour quote half size
    lock_hour: int = 20                        # UTC hour from which profit is protected
    flatten_minute: int = 23 * 60 + 52         # UTC minute of day to go flat before the reset
    max_actions_per_min: int = 24              # signed places + cancels per minute


@dataclass(frozen=True)
class Quote:
    side: str          # "BUY" or "SELL"
    price: Decimal
    qty: Decimal
    reduce_only: bool = False
    ioc: bool = False  # a price-protected taker order instead of a resting post-only quote


@dataclass
class Decision:
    quotes: list[Quote] = field(default_factory=list)
    flatten: bool = False      # send a reduce-only IOC for the whole position
    halt: bool = False         # no new risk for the rest of the UTC day
    reason: str = "quote"


def snap_down(x: Decimal, tick: Decimal) -> Decimal:
    return (x / tick).to_integral_value(rounding=ROUND_FLOOR) * tick


def snap_up(x: Decimal, tick: Decimal) -> Decimal:
    return (x / tick).to_integral_value(rounding=ROUND_CEILING) * tick


def snap_qty(x: Decimal, step: Decimal) -> Decimal:
    return snap_down(x, step)


def recent_move_bps(history: list[Decimal]) -> Decimal:
    """Largest distance, in bps, between the newest fair price and any in the window."""
    if len(history) < 2 or history[-1] == 0:
        return Decimal(0)
    last = history[-1]
    return max(abs(last - h) for h in history[:-1]) / last / BPS


def decide(book: Book, position: Decimal, day_pnl: Decimal, minute_of_day: int,
           fair_history: list[Decimal], p: Params = Params(), r: Risk = Risk(),
           halted: bool = False) -> Decision:
    fair = book.fair
    if fair is None:
        return Decision(reason="no_price")
    if halted or day_pnl <= -r.max_daily_loss:
        return Decision(flatten=position != 0, halt=True, reason="daily_loss_stop")
    if minute_of_day >= r.flatten_minute:
        return Decision(flatten=position != 0, reason="end_of_day_flat")
    if not book.admission_open:
        return Decision(reason="admission_closed")
    move = recent_move_bps(fair_history[-p.vol_window:])
    if move > p.vol_pause_bps:
        # Fast market: stop adding risk, but keep a reduce-only quote to work inventory out.
        return Decision(quotes=_reduce_quote(book, position, fair, p), reason="volatility_pause")

    take = _stale_take(book, position, fair, p)
    if take:
        return Decision(quotes=[take], reason="take_stale_level")

    qty = p.order_qty
    if day_pnl >= r.lock_profit and minute_of_day >= r.lock_hour * 60:
        qty = max(book.step, snap_qty(qty / 2, book.step))
    inv = position / p.max_position if p.max_position else Decimal(0)
    center = fair * (1 - inv * p.skew_bps * BPS)
    half = p.half_spread_bps * BPS * fair
    bid = snap_down(center - half, book.tick)
    ask = snap_up(center + half, book.tick)
    # Never cross the book: post-only orders that would take are rejected anyway.
    if book.best_ask is not None:
        bid = min(bid, book.best_ask - book.tick)
    if book.best_bid is not None:
        ask = max(ask, book.best_bid + book.tick)
    quotes: list[Quote] = []
    if position + qty <= p.max_position:
        quotes.append(Quote("BUY", bid, qty))
    if position - qty >= -p.max_position:
        quotes.append(Quote("SELL", ask, qty))
    return Decision(quotes=quotes)


def _reduce_quote(book: Book, position: Decimal, fair: Decimal, p: Params) -> list[Quote]:
    if position == 0:
        return []
    half = p.half_spread_bps * BPS * fair
    qty = min(abs(position), p.order_qty)
    if position > 0:
        px = snap_up(fair + half, book.tick)
        if book.best_bid is not None:
            px = max(px, book.best_bid + book.tick)
        return [Quote("SELL", px, qty, reduce_only=True)]
    px = snap_down(fair - half, book.tick)
    if book.best_ask is not None:
        px = min(px, book.best_ask - book.tick)
    return [Quote("BUY", px, qty, reduce_only=True)]


def _stale_take(book: Book, position: Decimal, fair: Decimal, p: Params) -> Quote | None:
    """The resting book follows the mark with a lag of seconds. When a level sits further
    through the mark than fees plus a buffer, take it with a limit IOC at exactly that level."""
    if p.take_edge_bps <= 0:
        return None
    edge = p.take_edge_bps * BPS * fair
    qty = p.order_qty
    if book.best_ask is not None and book.best_ask <= fair - edge and position + qty <= p.max_position:
        return Quote("BUY", book.best_ask, min(qty, book.asks[0][1]), ioc=True)
    if book.best_bid is not None and book.best_bid >= fair + edge and position - qty >= -p.max_position:
        return Quote("SELL", book.best_bid, min(qty, book.bids[0][1]), ioc=True)
    return None
