"""Risk limit configuration. Every field maps to a knob in configs/agent.yaml."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RiskLimits:
    q_max: int = 40  # hard inventory cap in lots; worst-case fills must respect it
    soft_limit: int = 25  # beyond this, quote only the inventory-reducing side
    max_order_lots: int = 10
    # Per-order notional ceiling in micro tick*lot. One lot at price P costs
    # P * FEE_SCALE micro, so at P~1e4 this permits ~1e2 lots, well above max_order_lots.
    max_notional_micro: int = 1_000_000_000_000
    price_band_ticks: int = 50  # orders must sit within +/- this of fair value
    throttle_msgs_per_step: int = 10  # cancels + new orders delivered per step
    order_to_trade_ceiling: float = 500.0  # cumulative messages / trades
    stale_steps: int = 5  # no quoting if the last market update is older than this
    kill_switch_drawdown_micro: int = 3_000_000_000  # latched flatten-only below this
    # When False the gate caps only realised inventory, ignoring resting orders.
    # This is the naive-inventory ablation and is expected to breach Q_max.
    worst_case_inventory: bool = True

    def __post_init__(self) -> None:
        if self.soft_limit > self.q_max:
            raise ValueError("soft_limit must not exceed q_max")
        if self.max_order_lots <= 0:
            raise ValueError("max_order_lots must be positive")
