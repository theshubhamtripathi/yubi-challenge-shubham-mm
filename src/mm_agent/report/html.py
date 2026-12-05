"""Assemble the benchmark summary (markdown) and the self-contained HTML report.

Both are generated from a StudyResult; no number is typed by hand. The HTML
embeds every plot as a base64 PNG, so it is one file with no external requests.
"""

from __future__ import annotations

import numpy as np

from ..analysis.markouts import markout_curve
from ..analysis.metrics import (
    StrategyStats,
    compare_to_baseline,
    episode_pnl_ticks,
    summarize_strategy,
)
from ..analysis.study import StudyResult
from . import plots

_BASELINES = ["B0_fixed", "B1_as", "B2_glft"]


def _stats_table_rows(study: StudyResult) -> list[StrategyStats]:
    return [summarize_strategy(name, study.flat(name)) for name in study.strategies]


def _fmt(x: float) -> str:
    return f"{x:,.1f}"


def _aggregate_md(stats: list[StrategyStats]) -> str:
    head = (
        "| Strategy | Episodes | PnL mean [95% CI] (ticks) | Sharpe | Mean maxDD | "
        "Uptime | Mean \\|q\\| | Msgs/ep | O/T | Kill% |\n"
        "|---|---|---|---|---|---|---|---|---|---|\n"
    )
    rows = []
    for s in stats:
        rows.append(
            f"| {s.name} | {s.n_episodes} | {_fmt(s.pnl.point)} "
            f"[{_fmt(s.pnl.low)}, {_fmt(s.pnl.high)}] | {s.sharpe_mean:.2f} | "
            f"{_fmt(s.mean_max_drawdown)} | {s.mean_quote_uptime:.0%} | "
            f"{s.mean_abs_inventory:.1f} | {s.mean_messages:.0f} | "
            f"{s.order_to_trade:.1f} | {s.kill_rate:.0%} |"
        )
    return head + "\n".join(rows)


def _paired_md(study: StudyResult) -> str:
    if "Ours" not in study.strategies:
        return ""
    ours = study.flat("Ours")
    lines = ["| Baseline | Mean (Ours - baseline) [95% CI] | Wilcoxon z | p (two-sided) |",
             "|---|---|---|---|"]
    for b in _BASELINES:
        if b not in study.strategies:
            continue
        cmp = compare_to_baseline(ours, study.flat(b), b)
        lines.append(
            f"| {b} | {_fmt(cmp.diff.point)} [{_fmt(cmp.diff.low)}, {_fmt(cmp.diff.high)}] "
            f"| {cmp.wilcoxon_z:.2f} | {cmp.wilcoxon_p:.3f} |"
        )
    return "\n".join(lines)


def _per_scenario_md(study: StudyResult) -> str:
    header = "| Scenario | " + " | ".join(study.strategies) + " |\n"
    header += "|" + "---|" * (len(study.strategies) + 1) + "\n"
    rows = []
    for scenario in study.scenarios:
        cells = [scenario]
        for name in study.strategies:
            eps = study.results[name][scenario]
            mean = float(np.mean([episode_pnl_ticks(r) for r in eps])) if eps else 0.0
            cells.append(_fmt(mean))
        rows.append("| " + " | ".join(cells) + " |")
    return header + "\n".join(rows)


def _markout_md(curves: dict[str, dict[int, float]]) -> str:
    if not curves:
        return "_No timeseries collected for markouts._"
    horizons = sorted(next(iter(curves.values())))
    head = "| Strategy | " + " | ".join(f"h={h}" for h in horizons) + " |\n"
    head += "|" + "---|" * (len(horizons) + 1) + "\n"
    rows = [
        "| " + name + " | " + " | ".join(f"{curve[h]:.2f}" for h in horizons) + " |"
        for name, curve in curves.items()
    ]
    return head + "\n".join(rows)


def _markout_curves(study: StudyResult) -> dict[str, dict[int, float]]:
    curves: dict[str, dict[int, float]] = {}
    for name in ("Ours", "B2_glft"):
        if name in study.strategies:
            eps = [r for r in study.flat(name) if r.mid.size > 0]
            if eps:
                curves[name] = markout_curve(eps)
    return curves


def _example_episode(study: StudyResult):  # type: ignore[no-untyped-def]
    if "Ours" not in study.strategies:
        return None
    for r in study.flat("Ours"):
        if r.mid.size > 0:
            return r
    return None


def _latency_md(study: StudyResult) -> str:
    lat = study.latency_us
    return (
        f"on_tick latency (us), warmed: p50 {lat['p50']:.1f}, "
        f"p99 {lat['p99']:.1f}, p999 {lat['p999']:.1f}"
    )


def build_summary(study: StudyResult) -> str:
    stats = _stats_table_rows(study)
    curves = _markout_curves(study)
    parts = [
        "# Benchmark summary",
        f"Profile: `{study.profile}` | scenarios: {len(study.scenarios)} | "
        f"seeds: {study.seeds[0]}..{study.seeds[-1]} ({len(study.seeds)}) | "
        f"config: `{study.config_path or 'default'}`",
        "",
        "## Aggregate results",
        _aggregate_md(stats),
        "",
        "## Paired comparison: Ours vs baselines (matched seeds)",
        _paired_md(study),
        "",
        "## Mean PnL per scenario (ticks)",
        _per_scenario_md(study),
        "",
        "## Markout curve (ticks/lot; less negative is better)",
        _markout_md(curves),
        "",
        "## Performance",
        _latency_md(study),
        "",
        "## Environment",
        f"python {study.env['python']} | {study.env['platform']} | {study.env['processor']}",
    ]
    return "\n".join(parts) + "\n"


def build_html(study: StudyResult) -> str:
    stats = _stats_table_rows(study)
    curves = _markout_curves(study)
    example = _example_episode(study)
    results_for_plots = {n: study.flat(n) for n in study.strategies}

    images = [plots.pnl_distribution(results_for_plots)]
    if example is not None:
        images.append(plots.example_episode(example))
        images.append(plots.spread_vs_tau(example))
    if curves:
        images.append(plots.markout_curves(curves))
    images.append(plots.pnl_decomposition(results_for_plots))

    def md_table_to_html(md: str) -> str:
        rows = [r for r in md.strip().split("\n") if r.startswith("|")]
        html_rows = []
        for i, row in enumerate(rows):
            if set(row.replace("|", "").strip()) <= {"-"}:
                continue
            cells = [c.strip() for c in row.strip().strip("|").split("|")]
            tag = "th" if i == 0 else "td"
            html_rows.append("<tr>" + "".join(f"<{tag}>{c}</{tag}>" for c in cells) + "</tr>")
        return "<table>" + "".join(html_rows) + "</table>"

    img_html = "".join(f'<img src="{src}" alt="plot"/>' for src in images)
    style = (
        "body{font-family:system-ui,Arial,sans-serif;max-width:1000px;margin:2rem auto;"
        "padding:0 1rem;color:#1a1a1a} table{border-collapse:collapse;margin:1rem 0;"
        "font-size:14px;overflow-x:auto;display:block} th,td{border:1px solid #ccc;"
        "padding:4px 8px;text-align:right} th:first-child,td:first-child{text-align:left}"
        " img{max-width:100%;margin:1rem 0;border:1px solid #eee}"
    )
    return (
        "<!doctype html><html><head><meta charset='utf-8'>"
        "<title>Market-making benchmark</title>"
        f"<style>{style}</style></head><body>"
        "<h1>Adversarial market-making benchmark</h1>"
        f"<p>Profile <b>{study.profile}</b>, {len(study.scenarios)} scenarios, "
        f"{len(study.seeds)} test seeds. {_latency_md(study)}.</p>"
        "<h2>Aggregate results</h2>" + md_table_to_html(_aggregate_md(stats))
        + "<h2>Paired vs baselines</h2>" + md_table_to_html(_paired_md(study))
        + "<h2>Mean PnL per scenario</h2>" + md_table_to_html(_per_scenario_md(study))
        + "<h2>Markout curve</h2>" + md_table_to_html(_markout_md(curves))
        + "<h2>Figures</h2>" + img_html
        + f"<hr><p>python {study.env['python']} | {study.env['platform']}</p>"
        "</body></html>"
    )
