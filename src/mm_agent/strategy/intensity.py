"""Online fill-intensity estimation for lambda(delta) = A * exp(-k * delta).

Each step we log, per side, the quoted depth delta (ticks from mid) and whether
that quote traded. Depths are bucketed; the empirical fill rate per bucket is a
noisy estimate of lambda(delta). We fit log lambda = log A - k*delta by weighted
least squares (weights = attempts), refit every N observations, shrink A and k
toward priors when data is thin, and clamp k to a sane band.
"""

from __future__ import annotations

import numpy as np


class Intensity:
    def __init__(
        self,
        prior_a: float = 1.5,
        prior_k: float = 0.6,
        k_min: float = 0.05,
        k_max: float = 5.0,
        decay: float = 0.999,
        refit_every: int = 200,
        shrink_strength: float = 40.0,
        max_depth_bucket: int = 40,
    ) -> None:
        self.prior_a = prior_a
        self.prior_k = prior_k
        self.k_min = k_min
        self.k_max = k_max
        self._decay = decay
        self._refit_every = refit_every
        self._shrink = shrink_strength
        self._nbuckets = max_depth_bucket + 1
        self._attempts = np.zeros(self._nbuckets)
        self._fills = np.zeros(self._nbuckets)
        self._a = prior_a
        self._k = prior_k
        self._since_refit = 0

    @property
    def a(self) -> float:
        return self._a

    @property
    def k(self) -> float:
        return self._k

    def observe(self, depth_ticks: float, filled: bool) -> None:
        bucket = int(round(max(0.0, depth_ticks)))
        if bucket >= self._nbuckets:
            bucket = self._nbuckets - 1
        self._attempts *= self._decay
        self._fills *= self._decay
        self._attempts[bucket] += 1.0
        if filled:
            self._fills[bucket] += 1.0
        self._since_refit += 1
        if self._since_refit >= self._refit_every:
            self._refit()
            self._since_refit = 0

    def _refit(self) -> None:
        attempts = self._attempts
        mask = attempts > 1e-6
        if mask.sum() < 2:
            return
        depths = np.arange(self._nbuckets)[mask]
        # Laplace-smoothed fill rate keeps the log finite when a bucket has no fills.
        rate = (self._fills[mask] + 0.5) / (attempts[mask] + 1.0)
        y = np.log(rate)
        w = attempts[mask]

        # Weighted least squares for y = log A - k*delta.
        wsum = w.sum()
        xw = (w * depths).sum() / wsum
        yw = (w * y).sum() / wsum
        cov = (w * (depths - xw) * (y - yw)).sum()
        var = (w * (depths - xw) ** 2).sum()
        if var <= 1e-9:
            return
        slope = cov / var
        intercept = yw - slope * xw

        k_hat = -slope
        a_hat = float(np.exp(intercept))

        # Shrink toward priors by effective sample size.
        n_eff = float(wsum)
        weight = n_eff / (n_eff + self._shrink)
        self._k = weight * k_hat + (1.0 - weight) * self.prior_k
        self._a = weight * a_hat + (1.0 - weight) * self.prior_a
        self._k = min(max(self._k, self.k_min), self.k_max)
        self._a = max(self._a, 1e-3)
