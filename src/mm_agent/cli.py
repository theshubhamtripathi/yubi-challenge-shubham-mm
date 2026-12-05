"""Command-line entry point: run | bench | report | play-stdio | gen-sample | tune.

Exit code 0 means the run passed every invariant; a RuntimeAuditor violation
surfaces as exit code 1. `mm run --profile demo` is the one-command demo that
`make run` invokes.
"""

from __future__ import annotations

import argparse
import pickle
import sys
from pathlib import Path

from .adapters.jsonl_stdio import run_stdio
from .adapters.sim_adapter import ablation_configs, baseline_configs, make_agent
from .analysis.study import StudyResult, run_study
from .report.html import build_html, build_summary
from .sim.auditor import AuditError
from .strategy.agent import AgentConfig

DEFAULT_CONFIG = "configs/agent.yaml"
REPORTS = Path("reports")


def _load_config(path: str) -> AgentConfig:
    p = Path(path)
    return AgentConfig.from_yaml(p) if p.exists() else AgentConfig()


def _save_study(study: StudyResult) -> Path:
    REPORTS.mkdir(exist_ok=True)
    out = REPORTS / f"study_{study.profile}.pkl"
    with out.open("wb") as fh:
        pickle.dump(study, fh)
    return out


def _latest_study() -> StudyResult:
    candidates = sorted(REPORTS.glob("study_*.pkl"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not candidates:
        raise FileNotFoundError("no study found; run `mm run` or `mm bench` first")
    with candidates[0].open("rb") as fh:
        return pickle.load(fh)


def _write_reports(study: StudyResult) -> None:
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / "summary.md").write_text(build_summary(study), encoding="utf-8")
    (REPORTS / "report.html").write_text(build_html(study), encoding="utf-8")


def _print_summary(study: StudyResult) -> None:
    print(build_summary(study))
    print(f"\nWrote {REPORTS/'summary.md'} and {REPORTS/'report.html'}")


def cmd_run(args: argparse.Namespace) -> int:
    base = _load_config(args.config)
    study = run_study(base, profile=args.profile, config_path=args.config)
    _save_study(study)
    _write_reports(study)
    _print_summary(study)
    return 0


def cmd_bench(args: argparse.Namespace) -> int:
    base = _load_config(args.config)
    strategies = {**baseline_configs(base), **ablation_configs(base)}
    study = run_study(
        base, profile=args.profile, config_path=args.config, strategy_configs=strategies
    )
    _save_study(study)
    _write_reports(study)
    _print_summary(study)
    return 0


def cmd_report(_: argparse.Namespace) -> int:
    study = _latest_study()
    _write_reports(study)
    print(f"Rebuilt reports from the {study.profile} study.")
    return 0


def cmd_play_stdio(args: argparse.Namespace) -> int:
    agent = make_agent(_load_config(args.config))
    run_stdio(agent)
    return 0


def cmd_gen_sample(args: argparse.Namespace) -> int:
    from .sim.runner import write_sample_stream

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    path = write_sample_stream(
        out / "book_stream.jsonl", scenario_name="random_mix", seed=1000, steps=200
    )
    print(f"Wrote sample snapshot stream to {path}")
    return 0


def cmd_tune(args: argparse.Namespace) -> int:
    # Enforce the anti-overfitting rule: tuning may only use train seeds (< 200).
    if args.seed >= 200:
        raise SystemExit(f"tune refuses seed {args.seed}: tuning is restricted to seeds < 200")
    import numpy as np

    from .sim.runner import run_episode
    from .sim.scenario import load_scenario

    base = _load_config(args.config)
    best: tuple[float | None, float] = (None, -float("inf"))
    for gamma in (0.04, 0.08, 0.16, 0.32):
        cfg = AgentConfig.from_dict({**base.__dict__, "gamma": gamma, "limits": {}})
        cfg.limits = base.limits
        total = 0.0
        for seed in range(args.seed, args.seed + 5):
            sc = load_scenario(args.scenario, np.random.default_rng(seed))
            sc.horizon = min(sc.horizon, 300)
            total += run_episode(make_agent(cfg), sc, seed=seed, collect_timeseries=False).pnl_micro
        if total > best[1]:
            best = (gamma, total)
    print(f"tune on {args.scenario} seeds {args.seed}..{args.seed+4}: best gamma={best[0]}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mm", description="Adversarial market-making agent.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_run = sub.add_parser("run", help="run a profile end to end and write the report")
    p_run.add_argument("--profile", default="demo", choices=["demo", "full"])
    p_run.add_argument("--config", default=DEFAULT_CONFIG)
    p_run.set_defaults(func=cmd_run)

    p_bench = sub.add_parser("bench", help="full study with baselines and ablations")
    p_bench.add_argument("--profile", default="full", choices=["demo", "full"])
    p_bench.add_argument("--config", default=DEFAULT_CONFIG)
    p_bench.set_defaults(func=cmd_bench)

    p_report = sub.add_parser("report", help="rebuild the report from the latest study")
    p_report.set_defaults(func=cmd_report)

    p_stdio = sub.add_parser("play-stdio", help="tournament stdio harness (JSONL in/out)")
    p_stdio.add_argument("--config", default=DEFAULT_CONFIG)
    p_stdio.set_defaults(func=cmd_play_stdio)

    p_gen = sub.add_parser("gen-sample", help="regenerate the committed sample stream")
    p_gen.add_argument("--out", default="data/sample")
    p_gen.set_defaults(func=cmd_gen_sample)

    p_tune = sub.add_parser("tune", help="small gamma sweep on train seeds (< 200)")
    p_tune.add_argument("--scenario", default="random_mix")
    p_tune.add_argument("--seed", type=int, default=0)
    p_tune.add_argument("--config", default=DEFAULT_CONFIG)
    p_tune.set_defaults(func=cmd_tune)

    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except AuditError as exc:
        sys.stderr.write(f"INVARIANT VIOLATION: {exc}\n")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
