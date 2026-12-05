from decimal import Decimal as D

from fairquote.market import Book
from fairquote.strategy import Params, Risk, decide, recent_move_bps, snap_down, snap_up


def book(mark="43000", bid="42990", ask="43010", open_=True):
    return Book(1, D(mark), ((D(bid), D("0.001")),), ((D(ask), D("0.001")),), D("0.1"), D("0.001"), open_)


def test_snapping_is_on_tick():
    assert snap_down(D("43000.07"), D("0.1")) == D("43000.0")
    assert snap_up(D("43000.01"), D("0.1")) == D("43000.1")


def test_flat_quotes_are_symmetric_and_on_grid():
    d = decide(book(), D(0), D(0), 600, [D(43000)] * 5)
    sides = {q.side: q for q in d.quotes}
    assert set(sides) == {"BUY", "SELL"}
    assert sides["BUY"].price < D(43000) < sides["SELL"].price
    for q in d.quotes:
        assert (q.price / D("0.1")) % 1 == 0


def test_quotes_never_cross_the_book():
    d = decide(book(mark="43100", bid="42990", ask="43010"), D(0), D(0), 600, [D(43100)] * 3, Params(take_edge_bps=D(0)))
    buy = next(q for q in d.quotes if q.side == "BUY")
    assert buy.price <= D(43010) - D("0.1")


def test_inventory_cap_removes_the_adding_side():
    d = decide(book(), Params().max_position, D(0), 600, [D(43000)] * 3)
    assert [q.side for q in d.quotes] == ["SELL"]


def test_long_inventory_skews_quotes_down():
    flat = {q.side: q.price for q in decide(book(), D(0), D(0), 600, [D(43000)] * 3).quotes}
    long = {q.side: q.price for q in decide(book(), D("0.003"), D(0), 600, [D(43000)] * 3).quotes}
    assert long["SELL"] < flat["SELL"] and long["BUY"] < flat["BUY"]


def test_daily_loss_stop_flattens_and_halts():
    d = decide(book(), D("0.002"), -Risk().max_daily_loss, 600, [D(43000)] * 3)
    assert d.flatten and d.halt and not d.quotes


def test_end_of_day_goes_flat():
    d = decide(book(), D("-0.001"), D(5), Risk().flatten_minute, [D(43000)] * 3)
    assert d.flatten and d.reason == "end_of_day_flat"


def test_volatility_pause_only_reduces():
    hist = [D(43000)] * 5 + [D(43300)]
    assert recent_move_bps(hist) > Params().vol_pause_bps
    d = decide(book(mark="43300", bid="43290", ask="43310"), D("0.002"), D(0), 600, hist)
    assert d.reason == "volatility_pause"
    assert all(q.reduce_only and q.side == "SELL" for q in d.quotes)


def test_closed_admission_places_nothing():
    d = decide(book(open_=False), D(0), D(0), 600, [D(43000)] * 3)
    assert d.quotes == [] and d.reason == "admission_closed"


def test_profit_lock_halves_size_late_in_day():
    d = decide(book(), D(0), Risk().lock_profit, Risk().lock_hour * 60 + 1, [D(43000)] * 3,
               Params(order_qty=D("0.002")))
    assert all(q.qty == D("0.001") for q in d.quotes)


def test_takes_a_stale_ask_below_the_mark():
    b = Book(1, D("43100"), ((D("42990"), D("0.001")),), ((D("43010"), D("0.002")),), D("0.1"), D("0.001"), True)
    d = decide(b, D(0), D(0), 600, [D("43100")] * 3, Params(vol_pause_bps=D("1000")))
    assert d.reason == "take_stale_level"
    assert d.quotes[0].ioc and d.quotes[0].side == "BUY" and d.quotes[0].price == D("43010")


def test_take_respects_inventory_cap():
    b = Book(1, D("43100"), ((D("42990"), D("0.001")),), ((D("43010"), D("0.002")),), D("0.1"), D("0.001"), True)
    d = decide(b, Params().max_position, D(0), 600, [D("43100")] * 3, Params(vol_pause_bps=D("1000")))
    assert d.reason != "take_stale_level"
