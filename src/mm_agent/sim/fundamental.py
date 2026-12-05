"""Fundamental value V_t: a jump-diffusion with a Markov regime switch.

Three regimes (calm, volatile, stressed) each set a diffusion volatility and a
jump intensity, all in ticks. The whole path is generated up front so that an
informed trader can legitimately peek h steps ahead through its own noisy signal;
nothing else is allowed to see V directly.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True, slots=True)
class Regime:
    diffusion_sigma: float  # per-step diffusion std, in ticks
    jump_prob: float  # per-step probability of a jump
    jump_sigma: float  # jump size std, in ticks


@dataclass(frozen=True, slots=True)
class FundamentalConfig:
    init_value: float = 10_000.0
    regimes: tuple[Regime, ...] = (
        Regime(diffusion_sigma=0.8, jump_prob=0.002, jump_sigma=15.0),  # calm
        Regime(diffusion_sigma=2.0, jump_prob=0.010, jump_sigma=30.0),  # volatile
        Regime(diffusion_sigma=4.0, jump_prob=0.030, jump_sigma=60.0),  # stressed
    )
    # Row-stochastic transition matrix over the regimes above.
    transition: tuple[tuple[float, ...], ...] = (
        (0.990, 0.009, 0.001),
        (0.040, 0.950, 0.010),
        (0.050, 0.100, 0.850),
    )
    start_regime: int = 0
    drift: float = 0.0  # deterministic per-step drift in ticks (0 = pure martingale)


def generate_path(cfg: FundamentalConfig, rng: np.random.Generator, n: int) -> np.ndarray:
    """Return an array of length n of fundamental values in ticks (float)."""
    transition = np.array(cfg.transition)
    value = cfg.init_value
    regime = cfg.start_regime
    out = np.empty(n, dtype=np.float64)
    for t in range(n):
        r = cfg.regimes[regime]
        value += cfg.drift + rng.normal(0.0, r.diffusion_sigma)
        if rng.random() < r.jump_prob:
            value += rng.normal(0.0, r.jump_sigma)
        value = max(value, 1.0)  # price stays positive
        out[t] = value
        regime = int(rng.choice(len(cfg.regimes), p=transition[regime]))
    return out
