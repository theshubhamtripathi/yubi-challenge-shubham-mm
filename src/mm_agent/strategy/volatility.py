"""Online volatility and a jump detector.

sigma is an EWMA of squared mid *tick-difference* returns, so it is expressed in
ticks per step and plugs straight into the tick-based quoting offsets (using log
returns would mix a dimensionless quantity into tick-valued spreads). The jump
detector compares the latest absolute return against a bipower-variation estimate
of local volatility, which is robust to the jump itself (Barndorff-Nielsen &
Shephard, 2004). When it fires we hold a jump flag for a cooldown.
"""

from __future__ import annotations

import math


class Volatility:
    def __init__(
        self,
        halflife_steps: float = 50.0,
        jump_c: float = 5.0,
        cooldown_steps: int = 10,
        prior_sigma: float = 1.0,
    ) -> None:
        self._alpha = 1.0 - math.exp(math.log(0.5) / halflife_steps)
        self._var = prior_sigma * prior_sigma
        self._bipower = prior_sigma * prior_sigma
        self._prev_mid: float | None = None
        self._prev_abs_ret: float | None = None
        self._jump_c = jump_c
        self._cooldown = cooldown_steps
        self._jump_timer = 0

    @property
    def sigma(self) -> float:
        return math.sqrt(max(self._var, 1e-12))

    @property
    def jump_flag(self) -> bool:
        return self._jump_timer > 0

    def update(self, mid: float) -> None:
        if self._jump_timer > 0:
            self._jump_timer -= 1
        if self._prev_mid is None:
            self._prev_mid = mid
            return
        ret = mid - self._prev_mid  # tick-difference return
        self._prev_mid = mid

        abs_ret = abs(ret)
        # Bipower variation uses the product of adjacent absolute returns, scaled
        # by (pi/2), so a single jump does not inflate the local-vol estimate.
        if self._prev_abs_ret is not None:
            bp = (math.pi / 2.0) * abs_ret * self._prev_abs_ret
            self._bipower += self._alpha * (bp - self._bipower)
        self._prev_abs_ret = abs_ret

        sigma_bp = math.sqrt(max(self._bipower, 1e-12))
        if abs_ret > self._jump_c * sigma_bp:
            self._jump_timer = self._cooldown

        self._var += self._alpha * (ret * ret - self._var)
