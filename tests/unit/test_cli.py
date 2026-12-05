"""CLI guards: tune refuses non-train seeds; config replace keeps nested limits."""

from __future__ import annotations

import dataclasses

import pytest

from mm_agent.cli import main
from mm_agent.strategy.agent import AgentConfig


def test_tune_refuses_test_seeds():
    with pytest.raises(SystemExit):
        main(["tune", "--seed", "250", "--scenario", "calm"])


def test_agent_config_replace_keeps_limits():
    # Regression: tune once used __dict__, which a slots dataclass does not have.
    base = AgentConfig()
    cfg = dataclasses.replace(base, gamma=0.5)
    assert cfg.gamma == 0.5
    assert cfg.limits == base.limits


def test_config_from_yaml_loads_limits():
    cfg = AgentConfig.from_yaml("configs/agent.yaml")
    assert cfg.model in {"glft", "as", "fixed"}
    assert cfg.limits.q_max > 0
