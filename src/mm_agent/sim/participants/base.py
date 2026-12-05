"""Participant protocol and the context each one sees on a step."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np

from ...core.types import BookSnapshot, Order, Side, TimeInForce, TradePrint

# A price far enough through the book that a marketable order clears any visible
# depth. Orders are IOC so an unmatched remainder is dropped, never left resting.
_SWEEP = 1000


@dataclass(slots=True)
class ParticipantContext:
    step: int
    snapshot: BookSnapshot
    trades: tuple[TradePrint, ...]
    rng: np.random.Generator
    v_now: float
    v_future: float
    my_orders: tuple[Order, ...]
    new_id: Callable[[], int]


@dataclass(slots=True)
class ParticipantAction:
    new_orders: list[Order] = field(default_factory=list)
    cancels: list[int] = field(default_factory=list)


class Participant(ABC):
    agent_id: str

    @abstractmethod
    def act(self, ctx: ParticipantContext) -> ParticipantAction: ...

    def reset(self) -> None:  # noqa: B027  (optional hook; stateless participants need no reset)
        """Clear any per-episode state. Default: nothing to clear."""


def marketable_order(
    agent_id: str, side: Side, lots: int, ctx: ParticipantContext
) -> Order:
    """An IOC order priced through the book to take `lots` of liquidity."""
    ref = ctx.snapshot
    if side is Side.BUY:
        anchor = ref.best_ask if ref.best_ask is not None else round(ctx.v_now)
        price = anchor + _SWEEP
    else:
        anchor = ref.best_bid if ref.best_bid is not None else round(ctx.v_now)
        price = max(1, anchor - _SWEEP)
    return Order(
        order_id=ctx.new_id(),
        agent_id=agent_id,
        side=side,
        price_ticks=price,
        lots=max(1, lots),
        tif=TimeInForce.IOC,
    )
