"""Aggregate episode results into the numbers the report and SUBMISSION quote.

PnL is reported in ticks (micro / FEE_SCALE). Per-episode Sharpe uses the per-step
change in marked-to-market equity. Strategies are run on identical (scenario, seed)
pairs, so results line up position-by-position for paired comparisons.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..accounting.ledger import FEE_SCALE
from ..sim.runner import EpisodeResult
from .stats import CI, bootstrap_ci, paired_bootstrap_ci, sharpe, wilcoxon_signed_rank


def episode_pnl_ticks(result: EpisodeResult) -> float:
    return result.pnl_micro / FEE_SCALE


def episode_sharpe(result: EpisodeResult) -> float:
    if result.equity_micro.size < 2:
        return 0.0
    per_step = np.diff(result.equity_micro) / FEE_SCALE
    return sharpe(per_step)


@dataclass(frozen=True, slots=True)
class StrategyStats:
    name: str
    n_episodes: int
    pnl: CI  # ticks
    sharpe_mean: float
    mean_max_drawdown: float  # ticks
    mean_quote_uptime: float
    mean_abs_inventory: float
    mean_messages: float
    order_to_trade: float
    time_at_soft_limit: float
    kill_rate: float


def summarize_strategy(name: str, results: list[EpisodeResult], seed: int = 0) -> StrategyStats:
    pnl = np.array([episode_pnl_ticks(r) for r in results])
    sharpes = np.array([episode_sharpe(r) for r in results])
    dd = np.array([r.max_drawdown_micro / FEE_SCALE for r in results])
    trades = sum(r.trades for r in results)
    messages = sum(r.messages for r in results)
    return StrategyStats(
        name=name,
        n_episodes=len(results),
        pnl=bootstrap_ci(pnl, seed=seed),
        sharpe_mean=float(sharpes.mean()) if sharpes.size else 0.0,
        mean_max_drawdown=float(dd.mean()) if dd.size else 0.0,
        mean_quote_uptime=float(np.mean([r.quote_uptime for r in results])),
        mean_abs_inventory=float(np.mean([r.mean_abs_inventory for r in results])),
        mean_messages=messages / len(results) if results else 0.0,
        order_to_trade=messages / trades if trades else float("inf"),
        time_at_soft_limit=float(np.mean([r.time_at_soft_limit for r in results])),
        kill_rate=float(np.mean([1.0 if r.kill_tripped else 0.0 for r in results])),
    )


@dataclass(frozen=True, slots=True)
class PairedComparison:
    baseline: str
    diff: CI  # mean (ours - baseline) in ticks
    wilcoxon_z: float
    wilcoxon_p: float


def compare_to_baseline(
    ours: list[EpisodeResult], baseline: list[EpisodeResult], baseline_name: str, seed: int = 0
) -> PairedComparison:
    a = np.array([episode_pnl_ticks(r) for r in ours])
    b = np.array([episode_pnl_ticks(r) for r in baseline])
    z, p = wilcoxon_signed_rank(a, b)
    return PairedComparison(
        baseline=baseline_name,
        diff=paired_bootstrap_ci(a, b, seed=seed),
        wilcoxon_z=z,
        wilcoxon_p=p,
    )
