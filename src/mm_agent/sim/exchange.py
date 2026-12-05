"""The exchange: a book plus a latency-delayed inbound message queue.

A message submitted at step t is delivered at t + latency, so quotes refresh with
a delay. Delivery within a step is in submission order, which keeps a run
byte-for-byte reproducible. The exchange only matches; cash and fees live in the
ledger, which reads the fills this produces.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..book.matching import match_order
from ..book.order_book import OrderBook
from ..core.events import CancelMsg, Message, NewOrderMsg
from ..core.types import BookSnapshot, Fill, Side, TradePrint


@dataclass(frozen=True, slots=True)
class ExchangeConfig:
    latency_agent: int = 2  # steps before our messages reach the book
    latency_participant: int = 1
    maker_rebate_per_lot: int = 0
    taker_fee_per_lot: int = 0
    depth_levels: int = 5


@dataclass(slots=True)
class _Pending:
    seq: int
    message: Message


class Exchange:
    def __init__(self, config: ExchangeConfig) -> None:
        self.config = config
        self.book = OrderBook()
        self._inbox: dict[int, list[_Pending]] = {}
        self._seq = 0
        self.last_trades: tuple[TradePrint, ...] = ()

    def submit(self, message: Message, now: int, latency: int) -> None:
        arrival = now + max(1, latency)
        self._seq += 1
        self._inbox.setdefault(arrival, []).append(_Pending(self._seq, message))

    def deliver(self, now: int) -> list[Fill]:
        """Apply every message scheduled for `now`, in submission order."""
        pending = self._inbox.pop(now, None)
        fills: list[Fill] = []
        if not pending:
            self.last_trades = ()
            return fills
        pending.sort(key=lambda p: p.seq)
        for item in pending:
            msg = item.message
            if isinstance(msg, NewOrderMsg):
                result = match_order(self.book, msg.order, now)
                fills.extend(result.fills)
            elif isinstance(msg, CancelMsg):
                self.book.cancel(msg.order_id)
        self.last_trades = tuple(
            TradePrint(
                ts=f.ts, price_ticks=f.price_ticks, lots=f.lots, aggressor_side=f.aggressor_side
            )
            for f in fills
        )
        return fills

    def snapshot(self, now: int) -> BookSnapshot:
        return self.book.snapshot(now, depth=self.config.depth_levels)

    def seed_order(self, msg: NewOrderMsg, now: int) -> list[Fill]:
        """Place liquidity directly on the book at t=0 before the loop starts."""
        return match_order(self.book, msg.order, now).fills
