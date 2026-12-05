"""Price-time priority matching for one incoming order.

A market order is expressed as an IOC order priced through the book (an
aggressive limit). The maker always sets the trade price, so resting liquidity
earns its posted edge. Self-trades are prevented by cancelling the resting order
of the same agent and moving on, so no self-trade is ever recorded (INV-03).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..core.types import Fill, Order, Side, TimeInForce
from .order_book import OrderBook


@dataclass(slots=True)
class MatchResult:
    fills: list[Fill] = field(default_factory=list)
    rested: bool = False
    remainder_lots: int = 0
    rejected: bool = False


def _crosses(aggressor: Side, limit_price: int, opposite_best: int) -> bool:
    if aggressor is Side.BUY:
        return opposite_best <= limit_price
    return opposite_best >= limit_price


def match_order(book: OrderBook, order: Order, ts: int) -> MatchResult:
    """Match `order` against `book`, mutating the book. Does not touch accounting."""
    opp = order.side.opposite
    result = MatchResult()
    remaining = order.lots

    def opposite_best() -> int | None:
        return book.best_ask if order.side is Side.BUY else book.best_bid

    # Post-only orders never take liquidity: if the top would cross, reject.
    if order.tif is TimeInForce.POST_ONLY:
        best = opposite_best()
        if best is not None and _crosses(order.side, order.price_ticks, best):
            result.rejected = True
            return result

    while remaining > 0:
        best = opposite_best()
        if best is None or not _crosses(order.side, order.price_ticks, best):
            break
        maker = book.front(opp, best)
        if maker is None:  # level emptied underneath us; re-read best
            continue
        if maker.agent_id == order.agent_id:
            # Self-trade prevention: drop our own resting order, keep matching.
            book.cancel(maker.order_id)
            continue
        traded = min(maker.remaining, remaining)
        maker.remaining -= traded
        remaining -= traded
        result.fills.append(
            Fill(
                ts=ts,
                price_ticks=maker.price_ticks,
                lots=traded,
                aggressor_side=order.side,
                maker_order_id=maker.order_id,
                taker_order_id=order.order_id,
                maker_agent=maker.agent_id,
                taker_agent=order.agent_id,
            )
        )
        if maker.remaining == 0:
            book.consume_front(opp, best)

    result.remainder_lots = remaining
    if remaining > 0 and order.tif is not TimeInForce.IOC:
        book.add(
            Order(
                order_id=order.order_id,
                agent_id=order.agent_id,
                side=order.side,
                price_ticks=order.price_ticks,
                lots=remaining,
                tif=order.tif,
            )
        )
        result.rested = True
    return result
