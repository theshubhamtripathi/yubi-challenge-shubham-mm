"""Golden tests: small hand-built books with exact expected fills and book state."""

from __future__ import annotations

from mm_agent.book.matching import match_order
from mm_agent.book.order_book import OrderBook
from mm_agent.core.types import Order, Side, TimeInForce


def test_marketable_buy_walks_three_ask_levels():
    book = OrderBook()
    book.add(Order(1, "lp", Side.SELL, 100, 1))
    book.add(Order(2, "lp", Side.SELL, 101, 1))
    book.add(Order(3, "lp", Side.SELL, 103, 1))
    result = match_order(book, Order(9, "t", Side.BUY, 200, 3, TimeInForce.IOC), ts=0)
    assert [(f.price_ticks, f.lots) for f in result.fills] == [(100, 1), (101, 1), (103, 1)]
    assert book.best_ask is None  # fully cleared
    assert result.remainder_lots == 0


def test_rest_then_get_hit_leaves_correct_remainder():
    book = OrderBook()
    # A GTC bid rests, then a seller takes part of it.
    match_order(book, Order(1, "mm", Side.BUY, 100, 5, TimeInForce.GTC), ts=0)
    assert book.best_bid == 100
    result = match_order(book, Order(2, "s", Side.SELL, 100, 2, TimeInForce.IOC), ts=1)
    assert result.fills[0].lots == 2
    assert book.front(Side.BUY, 100).remaining == 3


def test_cancel_removes_level_and_updates_best():
    book = OrderBook()
    match_order(book, Order(1, "mm", Side.BUY, 100, 2, TimeInForce.GTC), ts=0)
    match_order(book, Order(2, "mm", Side.BUY, 99, 2, TimeInForce.GTC), ts=0)
    assert book.best_bid == 100
    book.cancel(1)
    assert book.best_bid == 99  # best falls to the next level
