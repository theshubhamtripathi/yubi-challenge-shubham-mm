"""INV-06: the ledger reconciles exactly against a replay of the fill log."""

from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st

from mm_agent.accounting.ledger import Ledger
from mm_agent.core.types import Fill, Side

_fills = st.lists(
    st.fixed_dictionaries(
        {
            "price": st.integers(min_value=1, max_value=20_000),
            "lots": st.integers(min_value=1, max_value=50),
            "aggressor": st.sampled_from([Side.BUY, Side.SELL]),
            "we_make": st.booleans(),
            "mid2": st.integers(min_value=2, max_value=40_000),
        }
    ),
    max_size=40,
)


@given(fills=_fills, rebate=st.integers(0, 50), fee=st.integers(0, 50))
def test_replay_reconciles_to_the_integer(fills, rebate, fee):
    led = Ledger("MM", maker_rebate_per_lot=rebate, taker_fee_per_lot=fee)
    for f in fills:
        maker = "MM" if f["we_make"] else "x"
        taker = "x" if f["we_make"] else "MM"
        led.on_fill(
            Fill(
                ts=0,
                price_ticks=f["price"],
                lots=f["lots"],
                aggressor_side=f["aggressor"],
                maker_order_id=1,
                taker_order_id=2,
                maker_agent=maker,
                taker_agent=taker,
            ),
            mid2_at_fill=f["mid2"],
        )
    cash, inv = Ledger.replay("MM", rebate, fee, led.own_fills)
    assert cash == led.cash_micro
    assert inv == led.inventory


@given(fills=_fills, final_mid2=st.integers(2, 40_000))
def test_decomposition_always_sums_to_total(fills, final_mid2):
    led = Ledger("MM", maker_rebate_per_lot=3, taker_fee_per_lot=7)
    for f in fills:
        maker = "MM" if f["we_make"] else "x"
        taker = "x" if f["we_make"] else "MM"
        led.on_fill(
            Fill(0, f["price"], f["lots"], f["aggressor"], 1, 2, maker, taker),
            mid2_at_fill=f["mid2"],
        )
    d = led.decomposition(final_mid2)
    assert d["spread_capture"] + d["inventory_pnl"] + d["fees"] == d["total"]
