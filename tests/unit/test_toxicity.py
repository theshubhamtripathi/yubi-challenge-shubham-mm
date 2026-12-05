"""Toxicity unit tests: VPIN self-baseline and the markout response."""

from __future__ import annotations

import numpy as np

from mm_agent.strategy.toxicity import Toxicity, _phi


def test_phi_is_standard_normal_cdf():
    assert abs(_phi(0.0) - 0.5) < 1e-12
    assert abs(_phi(1.96) - 0.975) < 1e-3


def test_vpin_deviation_settles_near_zero_under_stationary_flow():
    rng = np.random.default_rng(0)
    tox = Toxicity(bucket_volume=50)
    mid = 1000.0
    for _ in range(4000):
        mid += rng.normal(0.0, 1.0)
        tox.observe_trade(volume=int(rng.integers(1, 6)), mid=mid)
    # Once the baseline has tracked the stationary level, deviation is small.
    assert tox.vpin_deviation < 0.2


def test_adverse_markout_raises_tau():
    calm = Toxicity()
    hot = Toxicity()
    for _ in range(50):
        calm.observe_markout(0.0)
        hot.observe_markout(-3.0)  # persistent adverse selection
    assert hot.score(ofi=0.0, jump_flag=False) > calm.score(ofi=0.0, jump_flag=False)


def test_jump_flag_raises_tau():
    tox = Toxicity()
    assert tox.score(ofi=0.0, jump_flag=True) > tox.score(ofi=0.0, jump_flag=False)
