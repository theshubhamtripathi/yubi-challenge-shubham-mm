"""Scenario-level tests: every regime runs clean, determinism, and behaviour checks.

Uses validation seeds (100-199); the test/reporting seeds (>=1000) are reserved.
The RuntimeAuditor runs inside every episode, so a per-step invariant breach in
any scenario fails here loudly.
"""

from __future__ import annotations

import copy

import numpy as np
import pytest

from mm_agent.sim.runner import run_episode
from mm_agent.sim.scenario import available_scenarios, load_scenario
from mm_agent.strategy.agent import AgentConfig, MMAgent

VALID_SEEDS = [100, 101, 102]


def _run(cfg, scenario, seed, horizon=180, **kw):
    sc = load_scenario(scenario, np.random.default_rng(seed))
    sc.horizon = min(sc.horizon, horizon)
    return run_episode(MMAgent(cfg), sc, seed=seed, **kw)


@pytest.mark.parametrize("scenario", available_scenarios())
def test_every_scenario_runs_clean(scenario):
    cfg = AgentConfig()
    for seed in VALID_SEEDS:
        res = _run(cfg, scenario, seed)
        assert abs(res.inventory).max() <= cfg.limits.q_max  # INV-01 held all episode
        assert res.horizon > 0


def test_determinism_same_seed_byte_identical():
    cfg = AgentConfig()
    a = _run(cfg, "random_mix", 123)
    b = _run(cfg, "random_mix", 123)
    assert a.pnl_micro == b.pnl_micro  # INV-10
    assert a.trades == b.trades
    assert np.array_equal(a.inventory, b.inventory)


def test_toxicity_layer_widens_spread_under_informed_flow():
    on = copy.deepcopy(AgentConfig())
    off = copy.deepcopy(AgentConfig())
    off.use_toxicity = False
    off.use_markout_floor = False
    spread_on = []
    spread_off = []
    for seed in VALID_SEEDS:
        r_on = _run(on, "informed_heavy", seed, horizon=300)
        r_off = _run(off, "informed_heavy", seed, horizon=300)
        spread_on.append(np.nanmean(r_on.our_ask - r_on.our_bid))
        spread_off.append(np.nanmean(r_off.our_ask - r_off.our_bid))
    assert np.nanmean(spread_on) > np.nanmean(spread_off)


def test_pull_logic_removes_quotes_during_flash_crash():
    res = _run(AgentConfig(), "flash_crash", 101, horizon=300)
    both_pulled = np.isnan(res.our_bid) & np.isnan(res.our_ask)
    assert both_pulled.sum() > 0  # some steps with both sides pulled under stress
