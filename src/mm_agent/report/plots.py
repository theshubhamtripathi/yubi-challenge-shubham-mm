"""Matplotlib figures for the report, each returned as a base64 PNG data URI.

matplotlib is imported here only; it never touches the hot path. Everything is
embedded so the HTML is a single self-contained file with no external requests.
"""

from __future__ import annotations

import base64
import io

import matplotlib

matplotlib.use("Agg")  # headless; no display needed
import matplotlib.pyplot as plt  # noqa: E402

from ..accounting.ledger import FEE_SCALE  # noqa: E402
from ..analysis.metrics import episode_pnl_ticks  # noqa: E402
from ..sim.runner import EpisodeResult  # noqa: E402


def _encode(fig: plt.Figure) -> str:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=96, bbox_inches="tight")
    plt.close(fig)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def pnl_distribution(results_by_strategy: dict[str, list[EpisodeResult]]) -> str:
    fig, ax = plt.subplots(figsize=(7, 3.5))
    labels = list(results_by_strategy)
    data = [[episode_pnl_ticks(r) for r in results_by_strategy[s]] for s in labels]
    ax.boxplot(data, tick_labels=labels, showmeans=True)
    ax.axhline(0.0, color="grey", lw=0.8, ls="--")
    ax.set_ylabel("PnL (ticks)")
    ax.set_title("PnL distribution per strategy (test seeds)")
    ax.tick_params(axis="x", rotation=30)
    return _encode(fig)


def example_episode(result: EpisodeResult) -> str:
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(8, 5), sharex=True)
    steps = range(result.mid.size)
    ax1.plot(steps, result.mid, color="black", lw=0.8, label="mid")
    ax1.plot(steps, result.our_bid, color="tab:green", lw=0.6, label="our bid")
    ax1.plot(steps, result.our_ask, color="tab:red", lw=0.6, label="our ask")
    ax1.set_ylabel("price (ticks)")
    ax1.legend(loc="upper left", fontsize=8)
    ax1.set_title(f"Example episode: {result.scenario} (seed {result.seed})")
    ax2.plot(steps, result.inventory, color="tab:blue", lw=0.8)
    ax2.axhline(0.0, color="grey", lw=0.6)
    ax2.set_ylabel("inventory (lots)")
    ax2.set_xlabel("step")
    return _encode(fig)


def spread_vs_tau(result: EpisodeResult) -> str:
    spread = result.our_ask - result.our_bid
    fig, ax = plt.subplots(figsize=(6, 3.5))
    ax.scatter(result.tau, spread, s=6, alpha=0.3, color="tab:purple")
    ax.set_xlabel("toxicity tau")
    ax.set_ylabel("quoted spread (ticks)")
    ax.set_title("Spread widens with toxicity")
    return _encode(fig)


def markout_curves(curves: dict[str, dict[int, float]]) -> str:
    fig, ax = plt.subplots(figsize=(6, 3.5))
    for name, curve in curves.items():
        horizons = sorted(curve)
        ax.plot(horizons, [curve[h] for h in horizons], marker="o", label=name)
    ax.axhline(0.0, color="grey", lw=0.8, ls="--")
    ax.set_xlabel("horizon (steps)")
    ax.set_ylabel("mean markout (ticks/lot)")
    ax.set_title("Markout vs horizon (less negative = better)")
    ax.legend(fontsize=8)
    return _encode(fig)


def pnl_decomposition(results_by_strategy: dict[str, list[EpisodeResult]]) -> str:
    labels = list(results_by_strategy)
    terms = ["spread_capture", "inventory_pnl", "fees"]
    import numpy as np

    values: dict[str, list[float]] = {t: [] for t in terms}
    for s in labels:
        agg = {t: 0.0 for t in terms}
        for r in results_by_strategy[s]:
            for t in terms:
                agg[t] += r.decomposition[t] / FEE_SCALE
        n = max(1, len(results_by_strategy[s]))
        for t in terms:
            values[t].append(agg[t] / n)

    fig, ax = plt.subplots(figsize=(7, 3.5))
    x = np.arange(len(labels))
    width = 0.25
    for i, t in enumerate(terms):
        ax.bar(x + (i - 1) * width, values[t], width, label=t)
    ax.axhline(0.0, color="grey", lw=0.8)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, rotation=30)
    ax.set_ylabel("mean PnL (ticks)")
    ax.set_title("PnL decomposition per strategy")
    ax.legend(fontsize=8)
    return _encode(fig)
