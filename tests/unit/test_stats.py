"""Statistics unit tests against known distributions."""

from __future__ import annotations

import numpy as np

from mm_agent.analysis.stats import bootstrap_ci, paired_bootstrap_ci, sharpe, wilcoxon_signed_rank


def test_bootstrap_ci_brackets_the_mean():
    rng = np.random.default_rng(0)
    data = rng.normal(10.0, 2.0, size=500)
    ci = bootstrap_ci(data, n_resamples=2000, seed=1)
    assert ci.low < ci.point < ci.high
    assert abs(ci.point - data.mean()) < 1e-9
    assert ci.low < 10.0 < ci.high  # true mean is covered


def test_bootstrap_ci_coverage_is_about_95_percent():
    rng = np.random.default_rng(2)
    covered = 0
    trials = 120
    for _ in range(trials):
        data = rng.normal(0.0, 1.0, size=80)
        ci = bootstrap_ci(data, n_resamples=800, seed=int(rng.integers(1, 1_000_000)))
        if ci.low <= 0.0 <= ci.high:
            covered += 1
    assert covered / trials > 0.88  # near nominal 95%, loose for the small trial count


def test_paired_bootstrap_detects_a_shift():
    rng = np.random.default_rng(3)
    a = rng.normal(5.0, 1.0, size=200)
    b = a - 2.0  # a is uniformly 2 above b
    ci = paired_bootstrap_ci(a, b, n_resamples=2000, seed=1)
    assert ci.low > 0.0  # difference is significantly positive


def test_wilcoxon_identical_samples_give_p_one():
    x = np.array([1.0, 2.0, 3.0, 4.0])
    z, p = wilcoxon_signed_rank(x, x)
    assert p == 1.0


def test_wilcoxon_clear_difference_is_significant():
    a = np.arange(1.0, 21.0)
    b = a - 3.0
    z, p = wilcoxon_signed_rank(a, b)
    assert p < 0.01


def test_sharpe_positive_drift_small_noise():
    rng = np.random.default_rng(4)
    pnl = rng.normal(1.0, 0.1, size=400)
    assert sharpe(pnl) > 10.0  # strong, consistent positive per-step PnL
