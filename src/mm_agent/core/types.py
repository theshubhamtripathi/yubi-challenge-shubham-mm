"""Value types for the whole system.

Units are integers wherever a fill or an inventory number is decided:
  - prices are integer *ticks*,
  - sizes are integer *lots*,
  - cash is kept in integer tick*lot units,
  - fees/rebates are integer micro-units with scale FEE_SCALE (see accounting).
Floats appear only inside estimators and never cross into these types.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum


class Side(IntEnum):
    """Order side. The integer value doubles as the inventory sign."""

    BUY = 1
    SELL = -1

    @property
    def opposite(self) -> Side:
        return Side.SELL if self is Side.BUY else Side.BUY


class TimeInForce(IntEnum):
    GTC = 0  # rest on the book until cancelled
    IOC = 1  # fill what you can now, drop the remainder
    POST_ONLY = 2  # never take liquidity; reject if it would cross


@dataclass(frozen=True, slots=True)
class Order:
    """An instruction to place one order, as seen by the exchange."""

    order_id: int
    agent_id: str
    side: Side
    price_ticks: int
    lots: int
    tif: TimeInForce = TimeInForce.GTC

    def __post_init__(self) -> None:
        if self.lots <= 0:
            raise ValueError(f"order {self.order_id}: lots must be positive, got {self.lots}")


@dataclass(frozen=True, slots=True)
class Fill:
    """One trade between a resting (maker) order and an incoming (taker) order."""

    ts: int
    price_ticks: int
    lots: int
    aggressor_side: Side
    maker_order_id: int
    taker_order_id: int
    maker_agent: str
    taker_agent: str


@dataclass(frozen=True, slots=True)
class PriceLevel:
    price_ticks: int
    lots: int


@dataclass(frozen=True, slots=True)
class BookSnapshot:
    """Top-of-book plus a few depth levels, as integers. Empty side => None best."""

    ts: int
    bids: tuple[PriceLevel, ...]  # descending by price
    asks: tuple[PriceLevel, ...]  # ascending by price

    @property
    def best_bid(self) -> int | None:
        return self.bids[0].price_ticks if self.bids else None

    @property
    def best_ask(self) -> int | None:
        return self.asks[0].price_ticks if self.asks else None

    @property
    def mid_ticks(self) -> float | None:
        if self.bids and self.asks:
            return (self.bids[0].price_ticks + self.asks[0].price_ticks) / 2.0
        return None

    @property
    def spread_ticks(self) -> int | None:
        if self.bids and self.asks:
            return self.asks[0].price_ticks - self.bids[0].price_ticks
        return None


@dataclass(frozen=True, slots=True)
class TradePrint:
    ts: int
    price_ticks: int
    lots: int
    aggressor_side: Side


@dataclass(frozen=True, slots=True)
class MarketView:
    """Everything the agent is allowed to see on a tick."""

    ts: int
    book: BookSnapshot
    recent_trades: tuple[TradePrint, ...]
    inventory_lots: int
    cash: int
    working_orders: tuple[Order, ...] = field(default_factory=tuple)


@dataclass(frozen=True, slots=True)
class QuoteIntent:
    """Desired two-sided quote from the strategy, before the risk gate."""

    bid_price_ticks: int | None
    bid_lots: int
    ask_price_ticks: int | None
    ask_lots: int


@dataclass(frozen=True, slots=True)
class DesiredOrder:
    side: Side
    price_ticks: int
    lots: int
    tif: TimeInForce = TimeInForce.POST_ONLY


@dataclass(frozen=True, slots=True)
class Decision:
    """What the agent wants done this tick: cancels first, then new orders."""

    cancels: tuple[int, ...] = ()
    new_orders: tuple[DesiredOrder, ...] = ()
