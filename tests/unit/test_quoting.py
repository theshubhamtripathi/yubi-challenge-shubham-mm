"""Quoting model unit tests: the GLFT and AS limit behaviours from the brief."""

from __future__ import annotations

import math

from mm_agent.strategy.quoting import avellaneda_stoikov, glft


def test_glft_symmetric_at_zero_inventory():
    q = glft(0.0, sigma=2.0, k=0.6, gamma=0.1, intensity_a=1.5)
    assert math.isclose(q.delta_bid, q.delta_ask, rel_tol=1e-12)


def test_glft_long_inventory_deepens_bid_and_tightens_ask():
    flat = glft(0.0, 2.0, 0.6, 0.1, 1.5)
    long = glft(2.0, 2.0, 0.6, 0.1, 1.5)
    assert long.delta_bid > flat.delta_bid  # less eager to buy more
    assert long.delta_ask < flat.delta_ask  # keener to sell down


def test_glft_short_inventory_is_mirror_of_long():
    long = glft(2.0, 2.0, 0.6, 0.1, 1.5)
    short = glft(-2.0, 2.0, 0.6, 0.1, 1.5)
    assert math.isclose(long.delta_bid, short.delta_ask, rel_tol=1e-9)
    assert math.isclose(long.delta_ask, short.delta_bid, rel_tol=1e-9)


def test_glft_larger_gamma_widens_total_spread():
    lo = glft(0.0, 2.0, 0.6, 0.05, 1.5)
    hi = glft(0.0, 2.0, 0.6, 0.50, 1.5)
    assert (hi.delta_bid + hi.delta_ask) > (lo.delta_bid + lo.delta_ask)


def test_as_symmetric_at_zero_inventory():
    q = avellaneda_stoikov(0.0, sigma=2.0, k=0.6, gamma=0.1, horizon=1.0)
    assert math.isclose(q.delta_bid, q.delta_ask, rel_tol=1e-12)


def test_as_long_inventory_skews_toward_selling():
    q = avellaneda_stoikov(3.0, 2.0, 0.6, 0.1, 1.0)
    assert q.delta_bid > q.delta_ask  # reservation price below mid when long
