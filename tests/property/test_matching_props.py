"""Property tests for the matching engine: INV-04 (no double fill) and INV-05
(book never crossed, non-negative resting lots) over random order streams.
"""

from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st

from mm_agent.book.matching import match_order
from mm_agent.book.order_book import OrderBook
from mm_agent.core.types import Order, Side, TimeInForce

_order = st.fixed_dictionaries(
    {
        "side": st.sampled_from([Side.BUY, Side.SELL]),
        "price": st.integers(min_value=95, max_value=105),
        "lots": st.integers(min_value=1, max_value=8),
        "tif": st.sampled_from([TimeInForce.GTC, TimeInForce.IOC, TimeInForce.POST_ONLY]),
        "agent": st.sampled_from(["a", "b", "c"]),
    }
)


@settings(max_examples=250)
@given(stream=st.lists(_order, min_size=1, max_size=40))
def test_random_stream_keeps_book_consistent(stream):
    book = OrderBook()
    submitted: dict[int, int] = {}
    traded: dict[int, int] = {}
    for oid, spec in enumerate(stream, start=1):
        order = Order(oid, spec["agent"], spec["side"], spec["price"], spec["lots"], spec["tif"])
        submitted[oid] = spec["lots"]
        result = match_order(book, order, ts=oid)

        for fill in result.fills:
            assert fill.lots > 0
            assert fill.maker_agent != fill.taker_agent  # INV-03: never self-trade
            traded[fill.maker_order_id] = traded.get(fill.maker_order_id, 0) + fill.lots
            traded[fill.taker_order_id] = traded.get(fill.taker_order_id, 0) + fill.lots

        # INV-05: the book is never crossed after matching, and no resting lot is <= 0.
        assert not book.is_crossed()
        for resting in book._index.values():
            assert resting.remaining > 0

        # INV-04: nothing trades more than it was submitted for.
        for tid, qty in traded.items():
            assert qty <= submitted[tid]
