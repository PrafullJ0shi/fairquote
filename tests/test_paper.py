import asyncio
from decimal import Decimal as D

from fairquote.exchange import MAKER_FEE, PaperExchange
from fairquote.market import Book
from fairquote.strategy import Quote


def mk(bid, ask, t=1):
    return Book(t, (D(bid) + D(ask)) / 2, ((D(bid), D(1)),), ((D(ask), D(1)),), D("0.1"), D("0.001"), True)


def test_round_trip_earns_spread_minus_maker_fees():
    books = iter([mk("100", "102"), mk("98", "99.5"), mk("101", "103"), mk("102.5", "104")])
    ex = PaperExchange(lambda: next(books), D(1000))

    async def go():
        await ex.read()
        await ex.place(Quote("BUY", D(100), D(1)))
        await ex.read()                      # ask 99.5 <= 100: bought at 100
        assert ex.position == 1
        await ex.read()
        await ex.place(Quote("SELL", D(102), D(1)))
        await ex.read()                      # bid 102.5 >= 102: sold at 102
    asyncio.run(go())
    assert ex.position == 0
    assert ex.wallet == D(1000) + D(2) - (D(100) + D(102)) * MAKER_FEE
    assert [f["role"] for f in ex.fills] == ["maker", "maker"]


def test_post_only_that_would_take_is_refused():
    ex = PaperExchange(lambda: mk("100", "101"), D(1000))

    async def go():
        await ex.read()
        try:
            await ex.place(Quote("BUY", D(101), D(1)))
        except RuntimeError as e:
            return str(e)
    assert asyncio.run(go()) == "post_only_would_take"
