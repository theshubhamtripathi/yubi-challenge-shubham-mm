"""Ledger unit tests: cash/inventory signs, decomposition, replay reconciliation."""

from __future__ import annotations

from mm_agent.accounting.ledger import FEE_SCALE, Ledger
from mm_agent.core.types import Fill, Side


def _fill(ts, price, lots, aggressor, maker, taker):
    return Fill(
        ts=ts,
        price_ticks=price,
        lots=lots,
        aggressor_side=aggressor,
        maker_order_id=1,
        taker_order_id=2,
        maker_agent=maker,
        taker_agent=taker,
    )


def test_maker_buy_increases_inventory_and_spends_cash():
    led = Ledger("MM", maker_rebate_per_lot=0, taker_fee_per_lot=0)
    # Our resting bid is hit by a seller: aggressor is SELL, we are maker -> we bought.
    led.on_fill(_fill(0, 100, 3, Side.SELL, "MM", "other"), mid2_at_fill=204)
    assert led.inventory == 3
    assert led.cash_micro == -100 * 3 * FEE_SCALE


def test_maker_sell_decreases_inventory_and_earns_cash():
    led = Ledger("MM")
    led.on_fill(_fill(0, 100, 2, Side.BUY, "MM", "other"), mid2_at_fill=198)
    assert led.inventory == -2
    assert led.cash_micro == 100 * 2 * FEE_SCALE


def test_fees_applied_by_role():
    maker = Ledger("MM", maker_rebate_per_lot=5, taker_fee_per_lot=20)
    maker.on_fill(_fill(0, 100, 1, Side.SELL, "MM", "x"), mid2_at_fill=200)
    assert maker.fees_micro == 5  # rebate credited

    taker = Ledger("MM", maker_rebate_per_lot=5, taker_fee_per_lot=20)
    taker.on_fill(_fill(0, 100, 1, Side.BUY, "x", "MM"), mid2_at_fill=200)
    assert taker.fees_micro == -20  # taker fee debited


def test_decomposition_terms_sum_to_total():
    led = Ledger("MM", maker_rebate_per_lot=3, taker_fee_per_lot=0)
    led.on_fill(_fill(0, 100, 2, Side.SELL, "MM", "x"), mid2_at_fill=202)  # sell at 100, mid 101
    led.on_fill(_fill(1, 99, 2, Side.BUY, "MM", "x"), mid2_at_fill=198)  # buy at 99, mid 99
    d = led.decomposition(mid2_final=200)
    assert d["spread_capture"] + d["inventory_pnl"] + d["fees"] == d["total"]


def test_replay_reconciles_to_the_integer():
    led = Ledger("MM", maker_rebate_per_lot=7, taker_fee_per_lot=11)
    led.on_fill(_fill(0, 100, 3, Side.SELL, "MM", "x"), 200)
    led.on_fill(_fill(1, 101, 2, Side.SELL, "MM", "x"), 202)
    led.on_fill(_fill(2, 98, 4, Side.BUY, "MM", "x"), 196)
    cash, inv = Ledger.replay("MM", 7, 11, led.own_fills)
    assert cash == led.cash_micro
    assert inv == led.inventory


def test_self_trade_raises():
    led = Ledger("MM")
    try:
        led.on_fill(_fill(0, 100, 1, Side.BUY, "MM", "MM"), 200)
    except ValueError:
        return
    raise AssertionError("expected a self-trade to raise in the ledger")
