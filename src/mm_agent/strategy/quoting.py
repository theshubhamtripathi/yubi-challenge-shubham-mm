"""Base quoting models: Avellaneda-Stoikov and the GLFT closed form.

Both return half-spread offsets measured in ticks *from the fair value*: the bid
is quoted at fair - delta_bid, the ask at fair + delta_ask. Inventory skew is
baked into the asymmetry of the two offsets, so the caller does not shift fair.

References:
  Avellaneda & Stoikov (2008), "High-frequency trading in a limit order book".
  Gueant, Lehalle & Fernandez-Tapia (2013), arXiv:1105.3115; Gueant (2017),
  "Optimal market making", closed-form infinite-horizon approximation.
"""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class QuoteOffsets:
    delta_bid: float  # ticks from fair down to our bid
    delta_ask: float  # ticks from fair up to our ask


def avellaneda_stoikov(
    inventory_units: float,
    sigma: float,
    k: float,
    gamma: float,
    horizon: float,
) -> QuoteOffsets:
    """AS reservation-price quotes. `inventory_units` is q in units of quote size."""
    if gamma <= 0 or k <= 0:
        raise ValueError("gamma and k must be positive")
    variance_term = gamma * sigma * sigma * horizon
    total_spread = variance_term + (2.0 / gamma) * math.log1p(gamma / k)
    half = total_spread / 2.0
    skew = inventory_units * variance_term  # reservation price shift away from fair
    return QuoteOffsets(delta_bid=skew + half, delta_ask=-skew + half)


def glft(
    inventory_units: float,
    sigma: float,
    k: float,
    gamma: float,
    intensity_a: float,
) -> QuoteOffsets:
    """GLFT infinite-horizon closed form. `inventory_units` is q in units of quote size.

    c1 = (1/gamma) ln(1 + gamma/k)
    c2 = sqrt( (sigma^2 gamma)/(2 k A) (1 + gamma/k)^(1 + k/gamma) )
    delta_bid = c1 + ((2q+1)/2) c2
    delta_ask = c1 - ((2q-1)/2) c2
    """
    if gamma <= 0 or k <= 0 or intensity_a <= 0:
        raise ValueError("gamma, k and A must be positive")
    ratio = gamma / k
    c1 = (1.0 / gamma) * math.log1p(ratio)
    base = (sigma * sigma * gamma) / (2.0 * k * intensity_a)
    c2 = math.sqrt(base * (1.0 + ratio) ** (1.0 + k / gamma))
    delta_bid = c1 + ((2.0 * inventory_units + 1.0) / 2.0) * c2
    delta_ask = c1 - ((2.0 * inventory_units - 1.0) / 2.0) * c2
    return QuoteOffsets(delta_bid=delta_bid, delta_ask=delta_ask)
