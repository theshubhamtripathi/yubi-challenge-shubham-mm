"""Small units: OMS diffing, clock, and limit validation."""

from __future__ import annotations

import pytest

from mm_agent.core.clock import Clock
from mm_agent.core.types import BookSnapshot, MarketView, Order, Side, TimeInForce
from mm_agent.oms.order_manager import OrderManager, TargetQuote
from mm_agent.risk.limits import RiskLimits


def _view(working):
    return MarketView(
        ts=0,
        book=BookSnapshot(0, (), ()),
        recent_trades=(),
        inventory_lots=0,
        cash=0,
        working_orders=tuple(working),
    )


def test_oms_places_both_sides_from_empty():
    oms = OrderManager("MM")
    d = oms.reconcile(_view([]), TargetQuote(bid_price=99, bid_lots=4, ask_price=101, ask_lots=4))
    sides = sorted(o.side for o in d.new_orders)
    assert sides == [Side.SELL, Side.BUY] or sides == [Side.BUY, Side.SELL]
    assert len(d.new_orders) == 2
    assert d.cancels == ()


def test_oms_keeps_resting_within_tolerance():
    oms = OrderManager("MM", price_tolerance=1)
    resting = [Order(5, "MM", Side.BUY, 99, 4, TimeInForce.POST_ONLY)]
    d = oms.reconcile(_view(resting), TargetQuote(99, 4, None, 0))  # same bid, no ask
    assert d.new_orders == ()  # kept in place
    assert d.cancels == ()


def test_oms_cancels_when_price_moves_beyond_tolerance():
    oms = OrderManager("MM", price_tolerance=1)
    resting = [Order(5, "MM", Side.BUY, 99, 4, TimeInForce.POST_ONLY)]
    d = oms.reconcile(_view(resting), TargetQuote(95, 4, None, 0))
    assert 5 in d.cancels
    assert any(o.side is Side.BUY and o.price_ticks == 95 for o in d.new_orders)


def test_oms_build_orders_assigns_unique_ids():
    oms = OrderManager("MM")
    d = oms.reconcile(_view([]), TargetQuote(99, 2, 101, 2))
    built = oms.build_orders(d.new_orders)
    ids = [o.order_id for o in built]
    assert len(set(ids)) == len(ids)
    assert all(o.agent_id == "MM" for o in built)


def test_clock_counts_and_finishes():
    clock = Clock(horizon=3)
    assert not clock.done
    clock.tick()
    clock.tick()
    clock.tick()
    assert clock.done


def test_clock_rejects_nonpositive_horizon():
    with pytest.raises(ValueError):
        Clock(0)


def test_limits_reject_inconsistent_config():
    with pytest.raises(ValueError):
        RiskLimits(q_max=10, soft_limit=20)
    with pytest.raises(ValueError):
        RiskLimits(max_order_lots=0)
