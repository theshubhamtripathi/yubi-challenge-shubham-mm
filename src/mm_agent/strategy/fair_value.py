"""Fair value: an imbalance-weighted micro-price plus a short-horizon OFI drift.

micro-price (Stoikov):  fair = Pa*I + Pb*(1-I),  I = Qb/(Qb+Qa)
order-flow imbalance (Cont, Kukanov & Stoikov, 2014) over the best level:
  e = 1{Pb>=Pb_}*qb - 1{Pb<=Pb_}*qb_ - 1{Pa<=Pa_}*qa + 1{Pa>=Pa_}*qa_
The drift coefficient beta on normalised OFI is learned online by recursive least
squares with a forgetting factor, regressing the next mid change on OFI. beta is
clamped and falls back to zero until enough samples exist.

Spoofer defence: imbalance uses only the top K levels and I is capped, so a large
fake layer deep in the book cannot drag fair value around.
"""

from __future__ import annotations

from ..core.types import BookSnapshot


class FairValue:
    def __init__(
        self,
        depth_levels: int = 2,
        imbalance_cap: float = 0.85,
        beta_clamp: float = 2.0,
        rls_forgetting: float = 0.995,
        rls_prior_var: float = 1000.0,
        warmup_samples: int = 50,
        ofi_scale_halflife: float = 50.0,
    ) -> None:
        self.depth_levels = depth_levels
        self.imbalance_cap = imbalance_cap
        self.beta_clamp = beta_clamp
        self._lambda = rls_forgetting
        self._p = rls_prior_var  # RLS covariance (scalar regression)
        self._beta = 0.0
        self._samples = 0
        self._warmup = warmup_samples
        self._ofi_alpha = 1.0 - 0.5 ** (1.0 / ofi_scale_halflife)
        self._ofi_scale = 1.0

        self._prev_bid: int | None = None
        self._prev_ask: int | None = None
        self._prev_qb = 0
        self._prev_qa = 0
        self._prev_mid: float | None = None
        self._prev_ofi_norm: float | None = None
        self._last_ofi = 0.0

    @property
    def beta(self) -> float:
        return self._beta

    @property
    def last_ofi(self) -> float:
        """The raw OFI computed on the most recent update (0 before the first)."""
        return self._last_ofi

    def _depth_size(self, snap: BookSnapshot, side_bids: bool) -> int:
        levels = snap.bids if side_bids else snap.asks
        return sum(level.lots for level in levels[: self.depth_levels])

    def update(self, snap: BookSnapshot) -> float | None:
        """Consume a snapshot; return the fair value in ticks, or None if one-sided."""
        if not snap.bids or not snap.asks:
            # Keep OFI state anchored but do not quote a fair value on a one-sided book.
            return None
        pb = snap.best_bid
        pa = snap.best_ask
        assert pb is not None and pa is not None
        qb = self._depth_size(snap, side_bids=True)
        qa = self._depth_size(snap, side_bids=False)

        imbalance = qb / (qb + qa) if (qb + qa) > 0 else 0.5
        imbalance = min(max(imbalance, 1.0 - self.imbalance_cap), self.imbalance_cap)
        micro = pa * imbalance + pb * (1.0 - imbalance)
        mid = (pb + pa) / 2.0

        ofi = self._order_flow_imbalance(pb, pa, qb, qa)
        self._last_ofi = ofi
        self._ofi_scale += self._ofi_alpha * (abs(ofi) - self._ofi_scale)
        ofi_norm = ofi / self._ofi_scale if self._ofi_scale > 1e-9 else 0.0

        self._learn(mid, ofi_norm)

        drift = self._beta * ofi_norm if self._samples >= self._warmup else 0.0
        self._prev_bid, self._prev_ask = pb, pa
        self._prev_qb, self._prev_qa = qb, qa
        self._prev_mid = mid
        self._prev_ofi_norm = ofi_norm
        return micro + drift

    def _order_flow_imbalance(self, pb: int, pa: int, qb: int, qa: int) -> float:
        if self._prev_bid is None or self._prev_ask is None:
            return 0.0
        e = 0.0
        if pb >= self._prev_bid:
            e += qb
        if pb <= self._prev_bid:
            e -= self._prev_qb
        if pa <= self._prev_ask:
            e -= qa
        if pa >= self._prev_ask:
            e += self._prev_qa
        return e

    def _learn(self, mid: float, ofi_norm: float) -> None:
        """RLS update of beta from (prev OFI -> realised mid change)."""
        if self._prev_mid is None or self._prev_ofi_norm is None:
            return
        target = mid - self._prev_mid
        x = self._prev_ofi_norm
        denom = self._lambda + x * x * self._p
        gain = (self._p * x) / denom
        self._beta += gain * (target - self._beta * x)
        self._p = (self._p - gain * x * self._p) / self._lambda
        self._beta = min(max(self._beta, -self.beta_clamp), self.beta_clamp)
        self._samples += 1
