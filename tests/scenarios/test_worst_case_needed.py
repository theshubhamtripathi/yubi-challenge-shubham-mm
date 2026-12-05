"""The minus-worst-case-inventory ablation: show the naive cap breaches Q_max.

This is the argument for counting resting orders in the inventory limit. With the
worst-case gate on, the cap holds every step; replaced by a naive realised-only
cap, simultaneous fills of resting orders push inventory past Q_max. We run the
naive variant with the auditor off (its whole point is that it would trip it).
"""

from __future__ import annotations

import dataclasses

import numpy as np

from mm_agent.sim.runner import run_episode
from mm_agent.sim.scenario import load_scenario
from mm_agent.strategy.agent import AgentConfig, MMAgent


def _config(worst_case: bool) -> AgentConfig:
    cfg = AgentConfig()
    cfg.quote_size = 10  # large quotes make the stacking easy to see
    limits = dataclasses.replace(
        cfg.limits, q_max=12, soft_limit=10, worst_case_inventory=worst_case
    )
    cfg.limits = limits
    return cfg


def _max_abs_inventory(worst_case: bool, audit: bool) -> int:
    peak = 0
    for seed in (100, 101, 102, 103):
        cfg = _config(worst_case)
        sc = load_scenario("high_vol", np.random.default_rng(seed))
        sc.horizon = min(sc.horizon, 400)
        res = run_episode(MMAgent(cfg), sc, seed=seed, audit=audit)
        peak = max(peak, int(abs(res.inventory).max()))
    return peak


def test_worst_case_gate_holds_the_cap():
    assert _max_abs_inventory(worst_case=True, audit=True) <= 12


def test_naive_inventory_breaches_the_cap():
    # Auditor off: the naive cap is expected to let inventory exceed Q_max.
    assert _max_abs_inventory(worst_case=False, audit=False) > 12
