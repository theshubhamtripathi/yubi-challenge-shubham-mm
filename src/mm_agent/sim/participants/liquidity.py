"""Benign participants that give the book depth and ordinary flow."""

from __future__ import annotations

from collections import deque

from ...core.types import Order, Side, TimeInForce
from .base import Participant, ParticipantAction, ParticipantContext, marketable_order


class NoiseTrader(Participant):
    """Poisson market orders, random side, lognormal size. Uninformed flow."""

    def __init__(self, order_prob: float = 0.5, size_mu: float = 0.7, size_sigma: float = 0.6):
        self.agent_id = "noise"
        self.order_prob = order_prob
        self.size_mu = size_mu
        self.size_sigma = size_sigma

    def act(self, ctx: ParticipantContext) -> ParticipantAction:
        if ctx.rng.random() >= self.order_prob:
            return ParticipantAction()
        side = Side.BUY if ctx.rng.random() < 0.5 else Side.SELL
        lots = int(ctx.rng.lognormal(self.size_mu, self.size_sigma)) + 1
        return ParticipantAction(new_orders=[marketable_order(self.agent_id, side, lots, ctx)])


class BackgroundLP(Participant):
    """Posts and cancels limit orders around a noisy V, giving the book shape."""

    def __init__(
        self,
        levels_per_side: int = 4,
        min_depth: int = 1,
        max_depth: int = 12,
        max_size: int = 6,
        churn_prob: float = 0.3,
        value_noise: float = 2.0,
    ):
        self.agent_id = "lp"
        self.levels_per_side = levels_per_side
        self.min_depth = min_depth
        self.max_depth = max_depth
        self.max_size = max_size
        self.churn_prob = churn_prob
        self.value_noise = value_noise

    def _post(self, ctx: ParticipantContext, center: int) -> list[Order]:
        orders: list[Order] = []
        for _ in range(self.levels_per_side):
            depth = int(ctx.rng.integers(self.min_depth, self.max_depth + 1))
            size = int(ctx.rng.integers(1, self.max_size + 1))
            orders.append(
                Order(ctx.new_id(), self.agent_id, Side.BUY, center - depth, size,
                      TimeInForce.POST_ONLY)
            )
            orders.append(
                Order(ctx.new_id(), self.agent_id, Side.SELL, center + depth, size,
                      TimeInForce.POST_ONLY)
            )
        return orders

    def act(self, ctx: ParticipantContext) -> ParticipantAction:
        center = round(ctx.v_now + ctx.rng.normal(0.0, self.value_noise))
        cancels = [o.order_id for o in ctx.my_orders if ctx.rng.random() < self.churn_prob]
        return ParticipantAction(new_orders=self._post(ctx, center), cancels=cancels)

    def seed(self, ctx: ParticipantContext) -> list[Order]:
        return self._post(ctx, round(ctx.v_now))


class MomentumTrader(Participant):
    """Follows the short-horizon mid return with small aggressive orders."""

    def __init__(self, window: int = 5, threshold: float = 1.5, trade_prob: float = 0.4):
        self.agent_id = "momentum"
        self.window = window
        self.threshold = threshold
        self.trade_prob = trade_prob
        self._mids: deque[float] = deque(maxlen=window)

    def reset(self) -> None:
        self._mids.clear()

    def act(self, ctx: ParticipantContext) -> ParticipantAction:
        mid = ctx.snapshot.mid_ticks
        if mid is None:
            return ParticipantAction()
        self._mids.append(mid)
        if len(self._mids) < self.window or ctx.rng.random() >= self.trade_prob:
            return ParticipantAction()
        move = self._mids[-1] - self._mids[0]
        if abs(move) < self.threshold:
            return ParticipantAction()
        side = Side.BUY if move > 0 else Side.SELL
        lots = int(ctx.rng.integers(1, 3))
        return ParticipantAction(new_orders=[marketable_order(self.agent_id, side, lots, ctx)])
