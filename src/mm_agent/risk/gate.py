"""The risk gate: the final authority between strategy and the exchange.

It can only *remove or shrink* orders, never add exposure or widen a quote
(INV-02). Emergency conditions (bad input, stale data, a tripped kill switch)
collapse the decision to cancels only. Every other path shrinks or drops
individual orders and passes the agent's own cancels through unchanged.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from ..accounting.ledger import FEE_SCALE
from ..core.types import Decision, DesiredOrder, Side
from .limits import RiskLimits


@dataclass(slots=True)
class RiskState:
    inventory: int
    open_bid_lots: int
    open_ask_lots: int
    our_resting_bid_px: int | None
    our_resting_ask_px: int | None
    fair_value_ticks: float
    data_age_steps: int
    working_order_ids: tuple[int, ...]
    cum_messages: int = 0
    cum_trades: int = 0
    extra_floats: tuple[float, ...] = field(default_factory=tuple)


class RiskGate:
    def __init__(self, limits: RiskLimits) -> None:
        self.limits = limits

    def _cancel_all(self, state: RiskState) -> Decision:
        return Decision(cancels=state.working_order_ids, new_orders=())

    def filter(self, decision: Decision, state: RiskState, kill_tripped: bool) -> Decision:
        lim = self.limits

        # 1. Fail safe on any non-finite input: flatten to cancels only (INV-08).
        floats = (state.fair_value_ticks, *state.extra_floats)
        if any(not math.isfinite(x) for x in floats):
            return self._cancel_all(state)

        # 2. Stale market data: stop quoting, pull everything.
        if state.data_age_steps > lim.stale_steps:
            return self._cancel_all(state)

        fair = round(state.fair_value_ticks)
        cancels = tuple(decision.cancels)

        # 3. Order-to-trade ceiling: once breached, send cancels but no new orders.
        ott = state.cum_messages / state.cum_trades if state.cum_trades > 0 else 0.0
        if ott > lim.order_to_trade_ceiling:
            return Decision(cancels=cancels, new_orders=())

        accepted: list[DesiredOrder] = []
        # Running inventory room, counting orders already accepted this step. With
        # worst-case on, resting orders count too, so the cap holds even if they all
        # fill at once; the naive ablation ignores them (and breaches Q_max).
        resting_bid = state.open_bid_lots if lim.worst_case_inventory else 0
        resting_ask = state.open_ask_lots if lim.worst_case_inventory else 0
        bid_room = lim.q_max - state.inventory - resting_bid
        ask_room = lim.q_max + state.inventory - resting_ask

        for order in decision.new_orders:
            lots = order.lots
            if lots <= 0:
                continue
            # Price band around fair value.
            if abs(order.price_ticks - fair) > lim.price_band_ticks:
                continue
            # Kill switch / soft limit: only allow the inventory-reducing side.
            if kill_tripped or abs(state.inventory) >= lim.soft_limit:
                reduces = (order.side is Side.BUY and state.inventory < 0) or (
                    order.side is Side.SELL and state.inventory > 0
                )
                if not reduces:
                    continue
            # Per-order size cap.
            lots = min(lots, lim.max_order_lots)
            # Notional cap.
            denom = order.price_ticks * FEE_SCALE
            if denom > 0:
                lots = min(lots, lim.max_notional_micro // denom)
            # Worst-case inventory cap: the limit holds even if every resting order fills.
            lots = min(lots, bid_room) if order.side is Side.BUY else min(lots, ask_room)
            if lots <= 0:
                continue
            if order.side is Side.BUY:
                bid_room -= lots
            else:
                ask_room -= lots
            accepted.append(
                DesiredOrder(
                    side=order.side, price_ticks=order.price_ticks, lots=lots, tif=order.tif
                )
            )

        accepted = self._prevent_crossing(accepted, state)
        accepted = self._apply_throttle(accepted, cancels, lim.throttle_msgs_per_step)
        return Decision(cancels=cancels, new_orders=tuple(accepted))

    def _prevent_crossing(
        self, orders: list[DesiredOrder], state: RiskState
    ) -> list[DesiredOrder]:
        """Drop any new order that would cross our own book or the opposite new quote."""
        new_bids = [o for o in orders if o.side is Side.BUY]
        new_asks = [o for o in orders if o.side is Side.SELL]

        ask_prices = [o.price_ticks for o in new_asks]
        if state.our_resting_ask_px is not None:
            ask_prices.append(state.our_resting_ask_px)
        ask_bound = min(ask_prices) if ask_prices else None

        bid_prices = [o.price_ticks for o in new_bids]
        if state.our_resting_bid_px is not None:
            bid_prices.append(state.our_resting_bid_px)
        bid_bound = max(bid_prices) if bid_prices else None

        kept: list[DesiredOrder] = []
        for o in orders:
            if o.side is Side.BUY and ask_bound is not None and o.price_ticks >= ask_bound:
                continue
            if o.side is Side.SELL and bid_bound is not None and o.price_ticks <= bid_bound:
                continue
            kept.append(o)
        return kept

    @staticmethod
    def _apply_throttle(
        orders: list[DesiredOrder], cancels: tuple[int, ...], budget: int
    ) -> list[DesiredOrder]:
        room = budget - len(cancels)
        if room <= 0:
            return []
        return orders[:room]
