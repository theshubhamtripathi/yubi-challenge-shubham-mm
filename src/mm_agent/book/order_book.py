"""A single-instrument limit order book with price-time priority.

The ladder is a dict keyed by integer tick price; each level is a FIFO deque of
resting orders. Best-of-book is tracked incrementally and recomputed by scanning
the live levels only when the current best empties. For the episode sizes here
that scan is cheap; the array-of-levels remedy for a 10x book is in DEFENSE.md.
"""

from __future__ import annotations

from collections import deque
from contextlib import suppress
from dataclasses import dataclass

from ..core.types import BookSnapshot, Order, PriceLevel, Side, TimeInForce


@dataclass(slots=True)
class RestingOrder:
    """A live order sitting on the book. `remaining` shrinks as it fills."""

    order_id: int
    agent_id: str
    side: Side
    price_ticks: int
    remaining: int


class OrderBook:
    def __init__(self) -> None:
        self._bids: dict[int, deque[RestingOrder]] = {}
        self._asks: dict[int, deque[RestingOrder]] = {}
        self._index: dict[int, RestingOrder] = {}  # order_id -> live order
        self._best_bid: int | None = None
        self._best_ask: int | None = None

    # --- queries -----------------------------------------------------------
    @property
    def best_bid(self) -> int | None:
        return self._best_bid

    @property
    def best_ask(self) -> int | None:
        return self._best_ask

    def contains(self, order_id: int) -> bool:
        return order_id in self._index

    def resting(self, order_id: int) -> RestingOrder | None:
        return self._index.get(order_id)

    def front(self, side: Side, price: int) -> RestingOrder | None:
        """The time-priority front order at a price level, or None if empty."""
        level = self._side_map(side).get(price)
        return level[0] if level else None

    def _side_map(self, side: Side) -> dict[int, deque[RestingOrder]]:
        return self._bids if side is Side.BUY else self._asks

    # --- mutation ----------------------------------------------------------
    def add(self, order: Order) -> None:
        """Rest an order at its price, at the back of that level's FIFO queue."""
        if order.order_id in self._index:
            raise ValueError(f"duplicate order id on book: {order.order_id}")
        resting = RestingOrder(
            order_id=order.order_id,
            agent_id=order.agent_id,
            side=order.side,
            price_ticks=order.price_ticks,
            remaining=order.lots,
        )
        levels = self._side_map(order.side)
        level = levels.get(order.price_ticks)
        if level is None:
            level = deque()
            levels[order.price_ticks] = level
        level.append(resting)
        self._index[order.order_id] = resting
        self._on_level_added(order.side, order.price_ticks)

    def cancel(self, order_id: int) -> bool:
        """Remove a live order. Returns False if it is unknown or already gone."""
        resting = self._index.pop(order_id, None)
        if resting is None:
            return False
        self._detach(resting)
        return True

    def _detach(self, resting: RestingOrder) -> None:
        levels = self._side_map(resting.side)
        level = levels.get(resting.price_ticks)
        if level is not None:
            with suppress(ValueError):
                level.remove(resting)
            if not level:
                del levels[resting.price_ticks]
                self._recompute_best(resting.side)

    def consume_front(self, side: Side, price: int) -> None:
        """Drop the fully filled order at the front of a level after a match."""
        levels = self._side_map(side)
        level = levels[price]
        done = level.popleft()
        self._index.pop(done.order_id, None)
        if not level:
            del levels[price]
            self._recompute_best(side)

    # --- best-of-book bookkeeping -----------------------------------------
    def _on_level_added(self, side: Side, price: int) -> None:
        if side is Side.BUY:
            if self._best_bid is None or price > self._best_bid:
                self._best_bid = price
        elif self._best_ask is None or price < self._best_ask:
            self._best_ask = price

    def _recompute_best(self, side: Side) -> None:
        levels = self._side_map(side)
        if not levels:
            if side is Side.BUY:
                self._best_bid = None
            else:
                self._best_ask = None
            return
        if side is Side.BUY:
            self._best_bid = max(levels)
        else:
            self._best_ask = min(levels)

    # --- snapshot ----------------------------------------------------------
    def snapshot(self, ts: int, depth: int = 5) -> BookSnapshot:
        bids = self._levels_sorted(Side.BUY, depth)
        asks = self._levels_sorted(Side.SELL, depth)
        return BookSnapshot(ts=ts, bids=bids, asks=asks)

    def _levels_sorted(self, side: Side, depth: int) -> tuple[PriceLevel, ...]:
        levels = self._side_map(side)
        prices = sorted(levels, reverse=(side is Side.BUY))[:depth]
        out: list[PriceLevel] = []
        for price in prices:
            lots = sum(o.remaining for o in levels[price])
            if lots > 0:
                out.append(PriceLevel(price_ticks=price, lots=lots))
        return tuple(out)

    def total_lots(self, side: Side) -> int:
        levels = self._side_map(side)
        return sum(o.remaining for level in levels.values() for o in level)

    def is_crossed(self) -> bool:
        return (
            self._best_bid is not None
            and self._best_ask is not None
            and self._best_bid >= self._best_ask
        )

    def orders_for(self, agent_id: str) -> list[Order]:
        """Live orders belonging to one agent, as Order records (remaining lots)."""
        out: list[Order] = []
        for resting in self._index.values():
            if resting.agent_id == agent_id:
                out.append(
                    Order(
                        order_id=resting.order_id,
                        agent_id=resting.agent_id,
                        side=resting.side,
                        price_ticks=resting.price_ticks,
                        lots=resting.remaining,
                        tif=TimeInForce.GTC,
                    )
                )
        return out
