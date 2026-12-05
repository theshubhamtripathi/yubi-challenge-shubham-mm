"""Risk-gate invariants: INV-02 monotone, INV-01 worst-case, INV-08/09 edge cases."""

from __future__ import annotations

from hypothesis import assume, given
from hypothesis import strategies as st

from mm_agent.core.types import Decision, DesiredOrder, Side, TimeInForce
from mm_agent.risk.gate import RiskGate, RiskState
from mm_agent.risk.limits import RiskLimits

LIMITS = RiskLimits()
GATE = RiskGate(LIMITS)
FAIR = 10_000.0


def _state(inventory=0, open_bid=0, open_ask=0, fair=FAIR, age=0, bid_px=None, ask_px=None):
    return RiskState(
        inventory=inventory,
        open_bid_lots=open_bid,
        open_ask_lots=open_ask,
        our_resting_bid_px=bid_px,
        our_resting_ask_px=ask_px,
        fair_value_ticks=fair,
        data_age_steps=age,
        working_order_ids=(1, 2),
    )


def test_normal_quote_passes_unshrunk():
    # Regression for the mis-scaled notional cap that once throttled quotes to 1 lot.
    decision = Decision(
        new_orders=(
            DesiredOrder(Side.BUY, 9_998, 4, TimeInForce.POST_ONLY),
            DesiredOrder(Side.SELL, 10_002, 4, TimeInForce.POST_ONLY),
        )
    )
    out = GATE.filter(decision, _state(), kill_tripped=False)
    lots = {o.side: o.lots for o in out.new_orders}
    assert lots == {Side.BUY: 4, Side.SELL: 4}


def test_nan_fair_cancels_all():
    out = GATE.filter(
        Decision(new_orders=(DesiredOrder(Side.BUY, 9_999, 4),)),
        _state(fair=float("nan")),
        kill_tripped=False,
    )
    assert out.new_orders == ()
    assert set(out.cancels) == {1, 2}


def test_stale_data_cancels_all():
    out = GATE.filter(
        Decision(new_orders=(DesiredOrder(Side.BUY, 9_999, 4),)),
        _state(age=LIMITS.stale_steps + 1),
        kill_tripped=False,
    )
    assert out.new_orders == ()
    assert set(out.cancels) == {1, 2}


_orders = st.lists(
    st.builds(
        DesiredOrder,
        side=st.sampled_from([Side.BUY, Side.SELL]),
        price_ticks=st.integers(min_value=9_960, max_value=10_040),
        lots=st.integers(min_value=1, max_value=30),
        tif=st.just(TimeInForce.POST_ONLY),
    ),
    max_size=6,
)


@given(
    orders=_orders,
    inventory=st.integers(min_value=-LIMITS.q_max, max_value=LIMITS.q_max),
    open_bid=st.integers(min_value=0, max_value=LIMITS.q_max),
    open_ask=st.integers(min_value=0, max_value=LIMITS.q_max),
    kill=st.booleans(),
)
def test_gate_is_monotone(orders, inventory, open_bid, open_ask, kill):
    """INV-02: every output order matches an input of the same side/price with <= lots."""
    decision = Decision(new_orders=tuple(orders))
    out = GATE.filter(decision, _state(inventory, open_bid, open_ask), kill_tripped=kill)
    assert len(out.new_orders) <= len(orders)
    for produced in out.new_orders:
        assert any(
            produced.side is o.side
            and produced.price_ticks == o.price_ticks
            and produced.lots <= o.lots
            for o in orders
        )


@given(
    orders=_orders,
    inventory=st.integers(min_value=-LIMITS.q_max, max_value=LIMITS.q_max),
    open_bid=st.integers(min_value=0, max_value=LIMITS.q_max),
    open_ask=st.integers(min_value=0, max_value=LIMITS.q_max),
)
def test_worst_case_inventory_bound(orders, inventory, open_bid, open_ask):
    """INV-01: even if every resting and newly accepted order fills, |inventory| <= Q_max."""
    # The gate can only hold a cap that the pre-existing state has not already broken
    # (it never cancels resting orders it did not place), so start from a feasible state.
    assume(inventory + open_bid <= LIMITS.q_max)
    assume(inventory - open_ask >= -LIMITS.q_max)
    out = GATE.filter(
        Decision(new_orders=tuple(orders)),
        _state(inventory, open_bid, open_ask),
        kill_tripped=False,
    )
    new_bid = sum(o.lots for o in out.new_orders if o.side is Side.BUY)
    new_ask = sum(o.lots for o in out.new_orders if o.side is Side.SELL)
    assert inventory + open_bid + new_bid <= LIMITS.q_max
    assert inventory - open_ask - new_ask >= -LIMITS.q_max


@given(orders=_orders)
def test_whole_ticks_lots_within_band(orders):
    """INV-09: every surviving order is whole ticks, a positive whole lot, within band."""
    out = GATE.filter(Decision(new_orders=tuple(orders)), _state(), kill_tripped=False)
    for o in out.new_orders:
        assert isinstance(o.price_ticks, int)  # whole tick
        assert isinstance(o.lots, int) and o.lots > 0  # whole, positive lot
        assert abs(o.price_ticks - round(FAIR)) <= LIMITS.price_band_ticks


@given(
    orders=st.lists(
        st.builds(
            DesiredOrder,
            side=st.sampled_from([Side.BUY, Side.SELL]),
            price_ticks=st.integers(min_value=9_000, max_value=11_000),
            lots=st.integers(min_value=1, max_value=30),
            tif=st.just(TimeInForce.POST_ONLY),
        ),
        min_size=1,
        max_size=6,
    )
)
def test_orders_outside_band_are_dropped(orders):
    """INV-09: orders beyond the band never survive, however far out they are placed."""
    out = GATE.filter(Decision(new_orders=tuple(orders)), _state(), kill_tripped=False)
    for o in out.new_orders:
        assert abs(o.price_ticks - round(FAIR)) <= LIMITS.price_band_ticks
