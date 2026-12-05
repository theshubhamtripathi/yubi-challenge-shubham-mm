"""Bootstrap confidence intervals and a paired significance test, in numpy only.

Every number reported by the benchmark comes from here, so these are unit-tested
against known distributions. No scipy: the Wilcoxon test uses the normal
approximation with a tie and continuity correction, which is adequate at the
sample sizes we report (and documented as such).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True, slots=True)
class CI:
    point: float
    low: float
    high: float


def bootstrap_ci(
    data: np.ndarray,
    n_resamples: int = 10_000,
    confidence: float = 0.95,
    seed: int = 0,
) -> CI:
    """Percentile bootstrap CI for the mean of `data`."""
    data = np.asarray(data, dtype=np.float64)
    if data.size == 0:
        return CI(float("nan"), float("nan"), float("nan"))
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, data.size, size=(n_resamples, data.size))
    means = data[idx].mean(axis=1)
    alpha = (1.0 - confidence) / 2.0
    low, high = np.quantile(means, [alpha, 1.0 - alpha])
    return CI(point=float(data.mean()), low=float(low), high=float(high))


def paired_bootstrap_ci(
    a: np.ndarray,
    b: np.ndarray,
    n_resamples: int = 10_000,
    confidence: float = 0.95,
    seed: int = 0,
) -> CI:
    """Percentile bootstrap CI for the mean paired difference a - b (matched seeds)."""
    a = np.asarray(a, dtype=np.float64)
    b = np.asarray(b, dtype=np.float64)
    if a.shape != b.shape:
        raise ValueError("paired_bootstrap_ci needs equal-length matched samples")
    return bootstrap_ci(a - b, n_resamples=n_resamples, confidence=confidence, seed=seed)


def wilcoxon_signed_rank(a: np.ndarray, b: np.ndarray) -> tuple[float, float]:
    """Wilcoxon signed-rank test (normal approximation). Returns (z, two-sided p).

    Zero differences are dropped (Wilcoxon's standard handling); ranks of tied
    magnitudes are averaged, and both the tie correction and a continuity
    correction are applied to the variance / statistic.
    """
    a = np.asarray(a, dtype=np.float64)
    b = np.asarray(b, dtype=np.float64)
    diff = a - b
    diff = diff[diff != 0.0]
    n = diff.size
    if n == 0:
        return 0.0, 1.0

    ranks = _average_ranks(np.abs(diff))
    w_plus = ranks[diff > 0].sum()
    w_minus = ranks[diff < 0].sum()
    t = min(w_plus, w_minus)

    mean_t = n * (n + 1) / 4.0
    _, counts = np.unique(np.abs(diff), return_counts=True)
    tie_term = (counts**3 - counts).sum()
    var_t = n * (n + 1) * (2 * n + 1) / 24.0 - tie_term / 48.0
    if var_t <= 0:
        return 0.0, 1.0
    z = (t - mean_t + 0.5) / math.sqrt(var_t)
    p = math.erfc(abs(z) / math.sqrt(2.0))
    return float(z), float(min(1.0, p))


def _average_ranks(values: np.ndarray) -> np.ndarray:
    order = np.argsort(values, kind="mergesort")
    ranks = np.empty_like(values)
    sorted_vals = values[order]
    i = 0
    n = values.size
    while i < n:
        j = i
        while j + 1 < n and sorted_vals[j + 1] == sorted_vals[i]:
            j += 1
        avg = (i + j) / 2.0 + 1.0  # ranks are 1-based
        ranks[order[i : j + 1]] = avg
        i = j + 1
    return ranks


def sharpe(per_step_pnl: np.ndarray) -> float:
    """Per-step Sharpe scaled to the episode length (mean/std * sqrt(n))."""
    x = np.asarray(per_step_pnl, dtype=np.float64)
    if x.size < 2:
        return 0.0
    sd = x.std(ddof=1)
    if sd == 0:
        return 0.0
    return float(x.mean() / sd * math.sqrt(x.size))
