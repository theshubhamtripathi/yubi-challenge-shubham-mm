"""Run the benchmark study: strategies x scenarios x test seeds, plus latency.

The demo profile is a small slice sized for the 3-minute `make run` budget; the
full profile is the complete study `make bench` reports. Both draw only from the
test seed range (>= 1000), never the tune/validation seeds.
"""

from __future__ import annotations

import platform
import time
from dataclasses import dataclass

import numpy as np

from ..adapters.sim_adapter import baseline_configs, make_agent
from ..sim.runner import AGENT_ID, EpisodeResult, run_episode
from ..sim.scenario import available_scenarios, load_scenario
from ..strategy.agent import AgentConfig

TEST_SEED_FLOOR = 1000

DEMO_SCENARIOS = ["calm", "informed_heavy", "flash_crash", "competing_mm"]
DEMO_SEEDS = [1000, 1001, 1002]
DEMO_HORIZON = 250

FULL_SEEDS = list(range(1000, 1020))

# Timeseries are kept only for these strategies (needed for markout curves and the
# example-episode plot); others run lean to save time and memory.
_TIMESERIES_STRATEGIES = {"Ours", "B2_glft"}


@dataclass(slots=True)
class StudyResult:
    profile: str
    scenarios: list[str]
    seeds: list[int]
    strategies: list[str]
    results: dict[str, dict[str, list[EpisodeResult]]]
    latency_us: dict[str, float]
    env: dict[str, str]
    horizon_cap: int | None = None
    config_path: str = ""

    def flat(self, strategy: str) -> list[EpisodeResult]:
        out: list[EpisodeResult] = []
        for scenario in self.scenarios:
            out.extend(self.results[strategy][scenario])
        return out


def _profile_spec(profile: str) -> tuple[list[str], list[int], int | None]:
    if profile == "demo":
        return DEMO_SCENARIOS, DEMO_SEEDS, DEMO_HORIZON
    if profile == "full":
        return available_scenarios(), FULL_SEEDS, None
    raise ValueError(f"unknown profile {profile!r}; use 'demo' or 'full'")


def run_study(
    base_config: AgentConfig,
    profile: str = "demo",
    config_path: str = "",
    strategy_configs: dict[str, AgentConfig] | None = None,
) -> StudyResult:
    scenarios, seeds, horizon_cap = _profile_spec(profile)
    strategies = strategy_configs or baseline_configs(base_config)

    results: dict[str, dict[str, list[EpisodeResult]]] = {}
    for name, cfg in strategies.items():
        per_scenario: dict[str, list[EpisodeResult]] = {}
        keep_ts = name in _TIMESERIES_STRATEGIES or profile == "demo"
        for scenario in scenarios:
            episodes: list[EpisodeResult] = []
            for seed in seeds:
                if seed < TEST_SEED_FLOOR:
                    raise ValueError(f"reporting must use test seeds >= {TEST_SEED_FLOOR}")
                sc = load_scenario(scenario, np.random.default_rng(seed))
                if horizon_cap is not None:
                    sc.horizon = min(sc.horizon, horizon_cap)
                agent = make_agent(cfg, agent_id=AGENT_ID)
                episodes.append(run_episode(agent, sc, seed=seed, collect_timeseries=keep_ts))
            per_scenario[scenario] = episodes
        results[name] = per_scenario

    latency = latency_benchmark(base_config)
    env = {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "processor": platform.processor() or "unknown",
    }
    return StudyResult(
        profile=profile,
        scenarios=scenarios,
        seeds=seeds,
        strategies=list(strategies),
        results=results,
        latency_us=latency,
        env=env,
        horizon_cap=horizon_cap,
        config_path=config_path,
    )


def latency_benchmark(
    base_config: AgentConfig, scenario: str = "random_mix", seed: int = 1000, steps: int = 3000
) -> dict[str, float]:
    """Measure on_tick latency percentiles in microseconds, after a warm-up."""
    from ..core.types import MarketView
    from ..sim.exchange import Exchange

    sc = load_scenario(scenario, np.random.default_rng(seed))
    sc.horizon = min(sc.horizon, steps)
    agent = make_agent(base_config)

    # Drive a real episode but time only the agent's on_tick via a wrapper.
    samples: list[float] = []
    original = agent.on_tick

    def timed(view: MarketView):  # type: ignore[no-untyped-def]
        start = time.perf_counter_ns()
        out = original(view)
        samples.append((time.perf_counter_ns() - start) / 1000.0)
        return out

    agent.on_tick = timed  # type: ignore[method-assign]
    run_episode(agent, sc, seed=seed, collect_timeseries=False)

    warm = np.array(samples[50:]) if len(samples) > 100 else np.array(samples)
    if warm.size == 0:
        return {"p50": 0.0, "p99": 0.0, "p999": 0.0}
    p50, p99, p999 = np.percentile(warm, [50, 99, 99.9])
    return {"p50": float(p50), "p99": float(p99), "p999": float(p999)}
