"""Toxic and adversarial participants. These are what the overlay defends against."""

from __future__ import annotations

from ...core.types import Order, Side, TimeInForce
from .base import Participant, ParticipantAction, ParticipantContext, marketable_order


class InformedTrader(Participant):
    """Sees V a few steps ahead through a noisy signal and hits mispriced quotes.

    This is the toxic flow: when its forecast edge over the mid clears a
    threshold it takes liquidity in the direction V is about to move, so whoever
    it trades against is adversely selected.
    """

    def __init__(self, noise: float = 4.0, edge_threshold: float = 6.0, max_lots: int = 6):
        self.agent_id = "informed"
        self.noise = noise
        self.edge_threshold = edge_threshold
        self.max_lots = max_lots

    def act(self, ctx: ParticipantContext) -> ParticipantAction:
        mid = ctx.snapshot.mid_ticks
        if mid is None:
            return ParticipantAction()
        signal = ctx.v_future + ctx.rng.normal(0.0, self.noise)
        edge = signal - mid
        if abs(edge) < self.edge_threshold:
            return ParticipantAction()
        side = Side.BUY if edge > 0 else Side.SELL
        lots = min(self.max_lots, 1 + int(abs(edge) / self.edge_threshold))
        return ParticipantAction(new_orders=[marketable_order(self.agent_id, side, lots, ctx)])


class Sniper(Participant):
    """Latency arbitrageur: right after a jump, takes quotes left on the stale side."""

    def __init__(self, jump_threshold: float = 12.0, max_lots: int = 8):
        self.agent_id = "sniper"
        self.jump_threshold = jump_threshold
        self.max_lots = max_lots
        self._last_v: float | None = None

    def reset(self) -> None:
        self._last_v = None

    def act(self, ctx: ParticipantContext) -> ParticipantAction:
        prev = self._last_v
        self._last_v = ctx.v_now
        if prev is None:
            return ParticipantAction()
        move = ctx.v_now - prev
        if abs(move) < self.jump_threshold:
            return ParticipantAction()
        # V jumped up: resting asks are now underpriced, so buy them. And vice versa.
        side = Side.BUY if move > 0 else Side.SELL
        lots = min(self.max_lots, 1 + int(abs(move) / self.jump_threshold) * 2)
        return ParticipantAction(new_orders=[marketable_order(self.agent_id, side, lots, ctx)])


class Spoofer(Participant):
    """Layers large depth on one side to tilt the microprice, then cancels it."""

    def __init__(self, layer_size: int = 40, distance: int = 2, hold_steps: int = 2):
        self.agent_id = "spoofer"
        self.layer_size = layer_size
        self.distance = distance
        self.hold_steps = hold_steps
        self._live: list[int] = []
        self._age = 0
        self._side = Side.BUY

    def reset(self) -> None:
        self._live = []
        self._age = 0
        self._side = Side.BUY

    def act(self, ctx: ParticipantContext) -> ParticipantAction:
        # Cancel the previous layer once it has sat long enough to move the price.
        if self._live and self._age >= self.hold_steps:
            cancels = self._live
            self._live = []
            self._age = 0
            return ParticipantAction(cancels=cancels)
        if self._live:
            self._age += 1
            return ParticipantAction()

        self._side = Side.BUY if ctx.rng.random() < 0.5 else Side.SELL
        center = round(ctx.v_now)
        if self._side is Side.BUY:
            price = center - self.distance
        else:
            price = center + self.distance
        order = Order(ctx.new_id(), self.agent_id, self._side, price, self.layer_size,
                      TimeInForce.POST_ONLY)
        self._live = [order.order_id]
        self._age = 0
        return ParticipantAction(new_orders=[order])


class Pinger(Participant):
    """Tiny IOC probes, with an occasional larger sweep once a quote is found."""

    def __init__(self, ping_prob: float = 0.3, sweep_prob: float = 0.05, sweep_lots: int = 10):
        self.agent_id = "pinger"
        self.ping_prob = ping_prob
        self.sweep_prob = sweep_prob
        self.sweep_lots = sweep_lots

    def act(self, ctx: ParticipantContext) -> ParticipantAction:
        roll = ctx.rng.random()
        side = Side.BUY if ctx.rng.random() < 0.5 else Side.SELL
        if roll < self.sweep_prob:
            return ParticipantAction(
                new_orders=[marketable_order(self.agent_id, side, self.sweep_lots, ctx)]
            )
        if roll < self.sweep_prob + self.ping_prob:
            return ParticipantAction(new_orders=[marketable_order(self.agent_id, side, 1, ctx)])
        return ParticipantAction()


class CompetingMM(Participant):
    """A rival maker that undercuts our best price by a tick. Models the tournament."""

    def __init__(self, size: int = 4, min_half_spread: int = 1):
        self.agent_id = "competing_mm"
        self.size = size
        self.min_half_spread = min_half_spread

    def act(self, ctx: ParticipantContext) -> ParticipantAction:
        snap = ctx.snapshot
        center = round(ctx.v_now)
        best_bid = snap.best_bid if snap.best_bid is not None else center - self.min_half_spread
        best_ask = snap.best_ask if snap.best_ask is not None else center + self.min_half_spread
        bid = best_bid + 1
        ask = best_ask - 1
        if bid >= ask:  # spread too tight to undercut; join just outside the mid
            bid = center - self.min_half_spread
            ask = center + self.min_half_spread
        cancels = [o.order_id for o in ctx.my_orders]
        orders = [
            Order(ctx.new_id(), self.agent_id, Side.BUY, bid, self.size, TimeInForce.POST_ONLY),
            Order(ctx.new_id(), self.agent_id, Side.SELL, ask, self.size, TimeInForce.POST_ONLY),
        ]
        return ParticipantAction(new_orders=orders, cancels=cancels)
