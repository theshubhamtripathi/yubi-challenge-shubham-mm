"""Markout analysis: realised PnL on our fills a few steps after execution.

For each fill, markout_h = side * (mid_{t+h} - mid_t) in ticks per lot, where
side is +1 for a buy and -1 for a sell. A negative mean markout is measured
adverse selection: the market moved against us right after we traded. The curve
of mean markout versus horizon is the clearest picture of adverse-selection
resistance, and is what the report plots for Ours against the GLFT baseline.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    from ..sim.runner import EpisodeResult

DEFAULT_HORIZONS = (1, 5, 20)


def markout_curve(
    results: list["EpisodeResult"], horizons: tuple[int, ...] = DEFAULT_HORIZONS
) -> dict[int, float]:
    """Lot-weighted mean markout (ticks per lot) at each horizon, pooled over episodes."""
    num: dict[int, float] = {h: 0.0 for h in horizons}
    den: dict[int, float] = {h: 0.0 for h in horizons}
    for res in results:
        mid = res.mid
        n = mid.size
        for fill in res.ledger.own_fills:
            sign = int(fill.side)  # Side.BUY = +1, Side.SELL = -1
            for h in horizons:
                j = fill.ts + h
                if j >= n or np.isnan(mid[j]) or np.isnan(mid[fill.ts]):
                    continue
                num[h] += sign * (mid[j] - mid[fill.ts]) * fill.lots
                den[h] += fill.lots
    return {h: (num[h] / den[h] if den[h] > 0 else 0.0) for h in horizons}
