"""Estimator unit tests: OFI on a toy book, intensity fit, volatility jump flag."""

from __future__ import annotations

import numpy as np

from mm_agent.core.types import BookSnapshot, PriceLevel
from mm_agent.strategy.fair_value import FairValue
from mm_agent.strategy.intensity import Intensity
from mm_agent.strategy.volatility import Volatility


def _snap(ts, bid, qb, ask, qa):
    return BookSnapshot(
        ts=ts,
        bids=(PriceLevel(bid, qb),),
        asks=(PriceLevel(ask, qa),),
    )


def test_ofi_matches_hand_computation():
    fv = FairValue(depth_levels=1)
    fv.update(_snap(0, 100, 5, 102, 5))  # first update: no prior, OFI 0
    fv.update(_snap(1, 100, 8, 102, 5))  # bid size grew by 3 at the same price
    # e = (+qb - qb_) at equal bid price, and 0 on the ask side => +3.
    assert fv.last_ofi == 3.0


def test_ofi_zero_when_book_is_static():
    fv = FairValue(depth_levels=1)
    fv.update(_snap(0, 100, 5, 102, 5))
    fv.update(_snap(1, 100, 5, 102, 5))
    assert fv.last_ofi == 0.0


def test_intensity_recovers_decay_rate():
    k_true = 0.5
    rng = np.random.default_rng(0)
    est = Intensity(refit_every=500)
    for _ in range(6000):
        depth = int(rng.integers(0, 12))
        filled = rng.random() < np.exp(-k_true * depth)
        est.observe(depth, filled)
    assert abs(est.k - k_true) < 0.2


def test_volatility_jump_flag_fires_on_large_move():
    vol = Volatility(halflife_steps=20, jump_c=4.0, cooldown_steps=5, prior_sigma=1.0)
    mid = 1000.0
    for _ in range(100):  # calm walk to settle the bipower estimate
        mid += 0.5
        vol.update(mid)
    assert not vol.jump_flag
    mid += 60.0  # a clear jump
    vol.update(mid)
    assert vol.jump_flag
    assert vol.sigma > 0.0


def test_volatility_jump_flag_clears_after_cooldown():
    vol = Volatility(halflife_steps=20, jump_c=4.0, cooldown_steps=3, prior_sigma=1.0)
    for _ in range(60):
        vol.update(1000.0)
    vol.update(1080.0)  # jump
    assert vol.jump_flag
    for _ in range(4):
        vol.update(1080.0)
    assert not vol.jump_flag
