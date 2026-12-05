"""Build a concrete episode setup by sampling a named scenario's parameter ranges.

Scenarios live in configs/scenarios/*.yaml and give *ranges*, never fixed price
paths. A `[lo, hi]` pair is sampled uniformly (integer if both bounds are ints);
a scalar is used as-is. This keeps every episode drawn fresh, so nothing can be
tuned to a specific path.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import yaml

from .exchange import ExchangeConfig
from .fundamental import FundamentalConfig
from .participants import (
    BackgroundLP,
    CompetingMM,
    InformedTrader,
    MomentumTrader,
    NoiseTrader,
    Participant,
    Pinger,
    Sniper,
    Spoofer,
)

_REGISTRY: dict[str, type[Participant]] = {
    "noise": NoiseTrader,
    "lp": BackgroundLP,
    "momentum": MomentumTrader,
    "informed": InformedTrader,
    "sniper": Sniper,
    "spoofer": Spoofer,
    "pinger": Pinger,
    "competing_mm": CompetingMM,
}

SCENARIO_DIR = Path(__file__).resolve().parents[2].parent / "configs" / "scenarios"


@dataclass(slots=True)
class ScenarioInstance:
    name: str
    horizon: int
    exchange: ExchangeConfig
    fundamental: FundamentalConfig
    participants: list[Participant]
    informed_horizon: int


def _sample(value: Any, rng: np.random.Generator) -> Any:
    is_range = isinstance(value, list) and len(value) == 2
    if is_range and all(isinstance(v, int | float) for v in value):
        lo, hi = value
        if isinstance(lo, int) and isinstance(hi, int):
            return int(rng.integers(lo, hi + 1))
        return float(rng.uniform(lo, hi))
    return value


def available_scenarios() -> list[str]:
    return sorted(p.stem for p in SCENARIO_DIR.glob("*.yaml"))


def load_scenario(name: str, rng: np.random.Generator) -> ScenarioInstance:
    path = SCENARIO_DIR / f"{name}.yaml"
    if not path.exists():
        raise FileNotFoundError(f"unknown scenario {name!r}; have {available_scenarios()}")
    spec = yaml.safe_load(path.read_text(encoding="utf-8"))

    horizon = int(_sample(spec.get("horizon", 1000), rng))
    informed_horizon = int(_sample(spec.get("informed_horizon", 5), rng))

    ex = spec.get("exchange", {})
    exchange = ExchangeConfig(
        latency_agent=int(_sample(ex.get("latency_agent", 2), rng)),
        latency_participant=int(_sample(ex.get("latency_participant", 1), rng)),
        maker_rebate_per_lot=int(_sample(ex.get("maker_rebate_per_lot", 0), rng)),
        taker_fee_per_lot=int(_sample(ex.get("taker_fee_per_lot", 0), rng)),
    )

    fund_spec = spec.get("fundamental", {})
    fundamental = FundamentalConfig(
        start_regime=int(fund_spec.get("start_regime", 0)),
        drift=float(_sample(fund_spec.get("drift", 0.0), rng)),
    )

    participants = _build_participants(spec.get("participants", []), rng)
    return ScenarioInstance(
        name=name,
        horizon=horizon,
        exchange=exchange,
        fundamental=fundamental,
        participants=participants,
        informed_horizon=informed_horizon,
    )


def _build_participants(specs: list[dict[str, Any]], rng: np.random.Generator) -> list[Participant]:
    participants: list[Participant] = []
    used_ids: dict[str, int] = {}
    for entry in specs:
        kind = entry["type"]
        cls = _REGISTRY[kind]
        count = int(_sample(entry.get("count", 1), rng))
        kwargs = {k: _sample(v, rng) for k, v in entry.items() if k not in ("type", "count")}
        for _ in range(count):
            participant = cls(**kwargs)
            base_id = participant.agent_id
            n = used_ids.get(base_id, 0)
            used_ids[base_id] = n + 1
            if n > 0:
                participant.agent_id = f"{base_id}#{n}"
            participants.append(participant)
    return participants
