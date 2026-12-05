"""Strategy factory: the full agent, the baselines and the ablations.

Baselines and ablations are pure config variants of the same code path, so there
is no separate, differently-tuned implementation to overfit. The full agent is
"Ours"; B0/B1/B2 and the minus-one-component ablations flip only config flags.
"""

from __future__ import annotations

import copy

from ..strategy.agent import AgentConfig, MMAgent

_NO_OVERLAY = {
    "use_toxicity": False,
    "use_markout_floor": False,
    "use_ofi_skew": False,
    "use_pull": False,
}


def make_agent(config: AgentConfig, agent_id: str = "MM") -> MMAgent:
    return MMAgent(copy.deepcopy(config), agent_id=agent_id)


def _with(base: AgentConfig, **overrides: object) -> AgentConfig:
    cfg = copy.deepcopy(base)
    for key, value in overrides.items():
        setattr(cfg, key, value)
    return cfg


def baseline_configs(base: AgentConfig) -> dict[str, AgentConfig]:
    """B0 fixed spread, B1 Avellaneda-Stoikov, B2 GLFT without the overlay, Ours."""
    return {
        "B0_fixed": _with(base, model="fixed", **_NO_OVERLAY),
        "B1_as": _with(base, model="as", **_NO_OVERLAY),
        "B2_glft": _with(base, model="glft", **_NO_OVERLAY),
        "Ours": copy.deepcopy(base),
    }


def ablation_configs(base: AgentConfig) -> dict[str, AgentConfig]:
    """Ours with exactly one component removed (naive-inventory handled in the runner)."""
    return {
        "Ours": copy.deepcopy(base),
        "minus_vpin": _with(base, use_toxicity=False),
        "minus_markout_floor": _with(base, use_markout_floor=False),
        "minus_ofi_skew": _with(base, use_ofi_skew=False),
        "minus_pull": _with(base, use_pull=False),
    }
