"""Matching engine unit and golden tests: price-time priority, IOC, post-only, STP."""

from __future__ import annotations

from mm_agent.book.matching import match_order
from mm_agent.book.order_book import OrderBook
from mm_agent.core.types import Order, Side, TimeInForce


def _o(oid, agent, side, price, lots, tif=TimeInForce.GTC):
    return Order(oid, agent, side, price, lots, tif)


def test_partial_fill_leaves_maker_remainder():
    book = OrderBook()
    book.add(_o(1, "lp", Side.SELL, 100, 5))
    result = match_order(book, _o(2, "taker", Side.BUY, 100, 3, TimeInForce.IOC), ts=0)
    assert len(result.fills) == 1
    assert result.fills[0].lots == 3
    assert result.fills[0].price_ticks == 100  # maker sets the price
    assert book.front(Side.SELL, 100).remaining == 2


def test_sweep_consumes_multiple_levels_in_price_order():
    book = OrderBook()
    book.add(_o(1, "lp", Side.SELL, 100, 2))
    book.add(_o(2, "lp", Side.SELL, 101, 2))
    book.add(_o(3, "lp", Side.SELL, 102, 2))
    result = match_order(book, _o(9, "t", Side.BUY, 101, 3, TimeInForce.IOC), ts=1)
    # Takes all of 100 and half of 101, never reaches 102.
    prices = [f.price_ticks for f in result.fills]
    assert prices == [100, 101]
    assert sum(f.lots for f in result.fills) == 3
    assert book.best_ask == 101
    assert book.front(Side.SELL, 101).remaining == 1


def test_fifo_time_priority_within_level():
    book = OrderBook()
    book.add(_o(1, "a", Side.BUY, 100, 2))
    book.add(_o(2, "b", Side.BUY, 100, 2))  # arrives later, same price
    result = match_order(book, _o(9, "t", Side.SELL, 100, 2, TimeInForce.IOC), ts=0)
    assert result.fills[0].maker_order_id == 1  # earliest order fills first


def test_ioc_remainder_is_dropped_not_rested():
    book = OrderBook()
    book.add(_o(1, "lp", Side.SELL, 100, 1))
    result = match_order(book, _o(2, "t", Side.BUY, 100, 5, TimeInForce.IOC), ts=0)
    assert sum(f.lots for f in result.fills) == 1
    assert result.remainder_lots == 4
    assert not result.rested
    assert not book.contains(2)


def test_gtc_remainder_rests():
    book = OrderBook()
    book.add(_o(1, "lp", Side.SELL, 100, 1))
    result = match_order(book, _o(2, "t", Side.BUY, 100, 5, TimeInForce.GTC), ts=0)
    assert result.rested
    assert book.best_bid == 100


def test_post_only_rejects_when_it_would_cross():
    book = OrderBook()
    book.add(_o(1, "lp", Side.SELL, 100, 2))
    result = match_order(book, _o(2, "mm", Side.BUY, 100, 2, TimeInForce.POST_ONLY), ts=0)
    assert result.rejected
    assert not result.fills
    assert not book.contains(2)


def test_post_only_rests_when_it_does_not_cross():
    book = OrderBook()
    book.add(_o(1, "lp", Side.SELL, 101, 2))
    result = match_order(book, _o(2, "mm", Side.BUY, 100, 2, TimeInForce.POST_ONLY), ts=0)
    assert result.rested
    assert book.best_bid == 100


def test_self_trade_prevention_cancels_resting_no_fill():
    book = OrderBook()
    book.add(_o(1, "mm", Side.SELL, 100, 2))  # our own resting ask
    result = match_order(book, _o(2, "mm", Side.BUY, 100, 2, TimeInForce.IOC), ts=0)
    assert result.fills == []  # never trade against ourselves (INV-03)
    assert not book.contains(1)  # STP cancelled the resting order


def test_golden_two_level_book_exact_fills():
    book = OrderBook()
    book.add(_o(1, "a", Side.BUY, 99, 3))
    book.add(_o(2, "a", Side.BUY, 98, 4))
    book.add(_o(3, "b", Side.SELL, 101, 5))
    # A sell of 5 at 98 lifts the 99 bid fully then 2 of the 98 bid.
    result = match_order(book, _o(9, "t", Side.SELL, 98, 5, TimeInForce.IOC), ts=0)
    assert [(f.price_ticks, f.lots) for f in result.fills] == [(99, 3), (98, 2)]
    assert book.best_bid == 98
    assert book.front(Side.BUY, 98).remaining == 2
    assert book.best_ask == 101
