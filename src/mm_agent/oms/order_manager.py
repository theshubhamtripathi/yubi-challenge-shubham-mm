"""Turn a desired two-sided quote into cancels and new orders.

We keep queue priority by leaving a resting order untouched whenever the desired
price is unchanged and the size is within tolerance. A replace happens only when
the price moves by at least a tick or the size drifts beyond the tolerance, which
also keeps the message rate down. The agent's true resting orders come from the
MarketView each tick, so the OMS never drifts out of sync with the exchange.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..core.types import Decision, DesiredOrder, MarketView, Order, Side, TimeInForce


@dataclass(frozen=True, slots=True)
class TargetQuote:
    bid_price: int | None
    bid_lots: int
    ask_price: int | None
    ask_lots: int


class OrderManager:
    def __init__(
        self, agent_id: str, size_tolerance: int = 1, price_tolerance: int = 1
    ) -> None:
        self.agent_id = agent_id
        self.size_tolerance = size_tolerance
        # A resting order within this many ticks of the target is left in place,
        # so small fair-value wiggles do not churn the quote or lose queue priority.
        self.price_tolerance = price_tolerance
        self._next_id = 1

    def _new_id(self) -> int:
        oid = self._next_id
        self._next_id += 1
        return oid

    def reset(self) -> None:
        self._next_id = 1

    def reconcile(self, view: MarketView, target: TargetQuote) -> Decision:
        working_bids = [o for o in view.working_orders if o.side is Side.BUY]
        working_asks = [o for o in view.working_orders if o.side is Side.SELL]

        cancels: list[int] = []
        new_orders: list[DesiredOrder] = []

        self._reconcile_side(
            Side.BUY, working_bids, target.bid_price, target.bid_lots, cancels, new_orders
        )
        self._reconcile_side(
            Side.SELL, working_asks, target.ask_price, target.ask_lots, cancels, new_orders
        )
        return Decision(cancels=tuple(cancels), new_orders=tuple(new_orders))

    def _reconcile_side(
        self,
        side: Side,
        working: list[Order],
        price: int | None,
        lots: int,
        cancels: list[int],
        new_orders: list[DesiredOrder],
    ) -> None:
        if price is None or lots <= 0:
            cancels.extend(o.order_id for o in working)
            return
        # Keep one resting order if it already matches closely; cancel the rest.
        keeper: Order | None = None
        for o in working:
            if (
                keeper is None
                and abs(o.price_ticks - price) <= self.price_tolerance
                and abs(o.lots - lots) <= self.size_tolerance
            ):
                keeper = o
            else:
                cancels.append(o.order_id)
        if keeper is None:
            new_orders.append(
                DesiredOrder(
                    side=side, price_ticks=price, lots=lots, tif=TimeInForce.POST_ONLY
                )
            )

    def build_orders(self, desired: tuple[DesiredOrder, ...]) -> list[Order]:
        """Assign ids to gate-approved desired orders, ready for the exchange."""
        out: list[Order] = []
        for d in desired:
            out.append(
                Order(
                    order_id=self._new_id(),
                    agent_id=self.agent_id,
                    side=d.side,
                    price_ticks=d.price_ticks,
                    lots=d.lots,
                    tif=d.tif,
                )
            )
        return out
