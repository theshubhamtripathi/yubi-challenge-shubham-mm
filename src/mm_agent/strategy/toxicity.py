"""Toxicity score tau in [0,1], combining several adverse-selection signals.

VPIN (Easley, Lopez de Prado & O'Hara, 2012) with bulk-volume classification:
within each volume bucket of size V, V_buy = V * Phi(dP / sigma_dP), and
VPIN = mean over recent buckets of |V_buy - V_sell| / V. We also fold in a
markout EWMA (realised adverse selection on our own fills), the absolute OFI
z-score, and the jump flag. A logistic maps the weighted signals to tau. The
weights are set by reasoning and validated on train seeds; VPIN's known
criticism (Andersen & Bondarenko, 2014) is why it is never used alone.
"""

from __future__ import annotations

import math


def _phi(x: float) -> float:
    """Standard normal CDF via erf."""
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _sigmoid(x: float) -> float:
    if x >= 0:
        z = math.exp(-x)
        return 1.0 / (1.0 + z)
    z = math.exp(x)
    return z / (1.0 + z)


class Toxicity:
    def __init__(
        self,
        bucket_volume: int = 100,
        n_buckets: int = 20,
        dprice_halflife: float = 50.0,
        ofi_z_halflife: float = 100.0,
        markout_halflife: float = 100.0,
        vpin_baseline_halflife: float = 80.0,
        weights: tuple[float, float, float, float] | None = None,
        bias: float = -2.0,
    ) -> None:
        self.bucket_volume = bucket_volume
        self.n_buckets = n_buckets
        # weights: [vpin deviation, |ofi| z, jump flag, -markout]. Bulk-volume VPIN
        # has a high, regime-independent floor, so we use its *deviation* from a slow
        # self-baseline and lean on measured adverse selection (markout) and jumps.
        # tau sits low in benign flow by construction; validated on train seeds only.
        self.weights = weights if weights is not None else (4.0, 0.2, 2.0, 1.0)
        self.bias = bias

        self._dp_alpha = 1.0 - 0.5 ** (1.0 / dprice_halflife)
        self._ofi_alpha = 1.0 - 0.5 ** (1.0 / ofi_z_halflife)
        self._mk_alpha = 1.0 - 0.5 ** (1.0 / markout_halflife)
        self._vpin_base_alpha = 1.0 - 0.5 ** (1.0 / vpin_baseline_halflife)

        self._dp_var = 1.0
        self._ofi_mean = 0.0
        self._ofi_var = 1.0
        self._markout_ewma = 0.0
        self._vpin_baseline = 0.0
        self._vpin_seen = False

        self._bucket_vol = 0
        self._bucket_buy = 0.0
        self._bucket_start_mid: float | None = None
        self._vpin_values: list[float] = []

    @property
    def vpin(self) -> float:
        return sum(self._vpin_values) / len(self._vpin_values) if self._vpin_values else 0.0

    @property
    def vpin_deviation(self) -> float:
        """How far current VPIN sits above its slow baseline (clamped at 0)."""
        return max(0.0, self.vpin - self._vpin_baseline)

    def observe_trade(self, volume: int, mid: float) -> None:
        if self._bucket_start_mid is None:
            self._bucket_start_mid = mid
        self._bucket_vol += volume
        if self._bucket_vol >= self.bucket_volume:
            self._close_bucket(mid)

    def _close_bucket(self, mid: float) -> None:
        start = self._bucket_start_mid if self._bucket_start_mid is not None else mid
        dp = mid - start
        self._dp_var += self._dp_alpha * (dp * dp - self._dp_var)
        sigma_dp = math.sqrt(max(self._dp_var, 1e-9))
        buy_fraction = _phi(dp / sigma_dp)
        v = float(self._bucket_vol)
        v_buy = v * buy_fraction
        v_sell = v - v_buy
        self._vpin_values.append(abs(v_buy - v_sell) / v)
        if len(self._vpin_values) > self.n_buckets:
            self._vpin_values.pop(0)
        current = self.vpin
        if not self._vpin_seen:
            self._vpin_baseline = current
            self._vpin_seen = True
        else:
            self._vpin_baseline += self._vpin_base_alpha * (current - self._vpin_baseline)
        self._bucket_vol = 0
        self._bucket_start_mid = mid

    def observe_ofi(self, ofi: float) -> None:
        self._ofi_mean += self._ofi_alpha * (ofi - self._ofi_mean)
        dev = ofi - self._ofi_mean
        self._ofi_var += self._ofi_alpha * (dev * dev - self._ofi_var)

    def observe_markout(self, markout_per_lot: float) -> None:
        self._markout_ewma += self._mk_alpha * (markout_per_lot - self._markout_ewma)

    def ofi_zscore(self, ofi: float) -> float:
        return (ofi - self._ofi_mean) / math.sqrt(max(self._ofi_var, 1e-9))

    def score(self, ofi: float, jump_flag: bool) -> float:
        w = self.weights
        features = (
            self.vpin_deviation,
            abs(self.ofi_zscore(ofi)),
            1.0 if jump_flag else 0.0,
            -self._markout_ewma,
        )
        z = self.bias + sum(wi * fi for wi, fi in zip(w, features, strict=True))
        return _sigmoid(z)
