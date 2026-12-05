"""Run one episode: fundamental path, participants, our agent and the exchange.

Timing per step t:
  1. deliver every message scheduled for t (fills land here);
  2. build the public market view and our agent's view (resting + in-flight MM
     orders, so the risk gate's worst-case inventory counts orders not yet acked);
  3. our agent decides; its messages are submitted with agent latency;
  4. each participant acts; their messages are submitted with participant latency;
  5. record metrics and run the invariant auditor.

Determinism: each participant and the fundamental get an independent RNG from a
single SeedSequence via spawn(), so adding a participant does not shift anyone
else's stream, and a fixed (seed, scenario) is byte-for-byte reproducible.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from ..accounting.ledger import FEE_SCALE, Ledger
from ..adapters.base import Agent
from ..core.events import CancelMsg, NewOrderMsg
from ..core.types import MarketView, Order, Side
from .auditor import RuntimeAuditor, StepAudit
from .exchange import Exchange
from .fundamental import generate_path
from .participants.base import ParticipantContext
from .participants.liquidity import BackgroundLP
from .scenario import ScenarioInstance

AGENT_ID = "MM"
_HALF = FEE_SCALE // 2


@dataclass(slots=True)
class EpisodeResult:
    scenario: str
    seed: int
    horizon: int
    pnl_micro: int
    decomposition: dict[str, int]
    messages: int
    trades: int
    maker_fills: int
    taker_fills: int
    quote_uptime: float
    time_at_soft_limit: float
    mean_abs_inventory: float
    max_drawdown_micro: int
    kill_tripped: bool
    ledger: Ledger
    equity_micro: np.ndarray = field(default_factory=lambda: np.zeros(0))
    inventory: np.ndarray = field(default_factory=lambda: np.zeros(0))
    mid: np.ndarray = field(default_factory=lambda: np.zeros(0))
    fair: np.ndarray = field(default_factory=lambda: np.zeros(0))
    our_bid: np.ndarray = field(default_factory=lambda: np.zeros(0))
    our_ask: np.ndarray = field(default_factory=lambda: np.zeros(0))
    tau: np.ndarray = field(default_factory=lambda: np.zeros(0))


class _IdGen:
    def __init__(self) -> None:
        self._n = 0

    def __call__(self) -> int:
        self._n += 1
        return self._n


def run_episode(
    agent: Agent,
    scenario: ScenarioInstance,
    seed: int,
    collect_timeseries: bool = True,
    audit: bool = True,
) -> EpisodeResult:
    agent.reset()
    n = scenario.horizon
    ih = scenario.informed_horizon

    ss = np.random.SeedSequence(seed)
    children = ss.spawn(len(scenario.participants) + 1)
    fund_rng = np.random.default_rng(children[0])
    part_rngs = [np.random.default_rng(c) for c in children[1:]]
    for p in scenario.participants:
        p.reset()

    path = generate_path(scenario.fundamental, fund_rng, n + ih + 1)

    exchange = Exchange(scenario.exchange)
    ledger = Ledger(
        AGENT_ID,
        maker_rebate_per_lot=scenario.exchange.maker_rebate_per_lot,
        taker_fee_per_lot=scenario.exchange.taker_fee_per_lot,
    )
    auditor = RuntimeAuditor(
        q_max=_limit(agent, "q_max"), throttle=_limit(agent, "throttle_msgs_per_step")
    )
    soft_limit = _limit(agent, "soft_limit")
    new_id = _IdGen()

    _seed_liquidity(exchange, scenario, part_rngs, path[0], new_id)

    # Equity and inventory are always recorded (cheap, and needed for Sharpe and the
    # worst-case inventory check); the heavier plot arrays are gated by collect_timeseries.
    equity_arr = np.zeros(n)
    inv_arr = np.zeros(n)
    ts = _TimeSeries(n) if collect_timeseries else None
    messages = trades = maker_fills = taker_fills = 0
    uptime = soft_steps = abs_inv_sum = 0
    peak_equity = 0
    max_dd = 0
    inflight: list[tuple[int, Order]] = []  # (arrival_step, order) not yet delivered

    for t in range(n):
        fills = exchange.deliver(t)
        inflight = [(a, o) for (a, o) in inflight if a > t]
        mid2 = _mid2(exchange, path[t])
        for f in fills:
            if f.maker_agent == AGENT_ID or f.taker_agent == AGENT_ID:
                ledger.on_fill(f, mid2)
                trades += 1
                if f.maker_agent == AGENT_ID:
                    maker_fills += 1
                else:
                    taker_fills += 1

        snap = exchange.snapshot(t)
        resting_mm = exchange.book.orders_for(AGENT_ID)
        working = tuple(resting_mm) + tuple(o for _, o in inflight)
        view = MarketView(
            ts=t,
            book=snap,
            recent_trades=exchange.last_trades,
            inventory_lots=ledger.inventory,
            cash=ledger.cash_micro,
            working_orders=working,
        )
        decision = agent.on_tick(view)

        step_msgs = len(decision.cancels) + len(decision.new_orders)
        messages += step_msgs
        for cid in decision.cancels:
            exchange.submit(CancelMsg(cid, AGENT_ID), t, scenario.exchange.latency_agent)
        increases_risk = False
        for d in decision.new_orders:
            order = Order(new_id(), AGENT_ID, d.side, d.price_ticks, d.lots, d.tif)
            arrival = t + max(1, scenario.exchange.latency_agent)
            exchange.submit(NewOrderMsg(order), t, scenario.exchange.latency_agent)
            inflight.append((arrival, order))
            if (d.side is Side.BUY and ledger.inventory >= 0) or (
                d.side is Side.SELL and ledger.inventory <= 0
            ):
                increases_risk = True

        _run_participants(exchange, scenario, part_rngs, path, t, ih, new_id)

        equity = ledger.mark_to_market(mid2)
        peak_equity = max(peak_equity, equity)
        max_dd = max(max_dd, peak_equity - equity)
        bid_px = max((o.price_ticks for o in resting_mm if o.side is Side.BUY), default=None)
        ask_px = min((o.price_ticks for o in resting_mm if o.side is Side.SELL), default=None)
        if bid_px is not None and ask_px is not None:
            uptime += 1
        if abs(ledger.inventory) >= soft_limit:
            soft_steps += 1
        abs_inv_sum += abs(ledger.inventory)

        if audit:
            auditor.check(
                StepAudit(
                    step=t,
                    inventory=ledger.inventory,
                    open_bid_lots=sum(o.lots for o in resting_mm if o.side is Side.BUY),
                    open_ask_lots=sum(o.lots for o in resting_mm if o.side is Side.SELL),
                    our_bid_px=bid_px,
                    our_ask_px=ask_px,
                    book_crossed=exchange.book.is_crossed(),
                    messages_this_step=step_msgs,
                    kill_tripped=_kill_tripped(agent),
                    new_order_increases_risk=increases_risk,
                )
            )

        equity_arr[t] = equity
        inv_arr[t] = ledger.inventory
        if ts is not None:
            ts.record(t, snap.mid_ticks, agent, bid_px, ask_px)

    final_mid2 = _mid2(exchange, path[n - 1])
    pnl = ledger.mark_to_market(final_mid2)
    return EpisodeResult(
        scenario=scenario.name,
        seed=seed,
        horizon=n,
        pnl_micro=pnl,
        decomposition=ledger.decomposition(final_mid2),
        messages=messages,
        trades=trades,
        maker_fills=maker_fills,
        taker_fills=taker_fills,
        quote_uptime=uptime / n,
        time_at_soft_limit=soft_steps / n,
        mean_abs_inventory=abs_inv_sum / n,
        max_drawdown_micro=max_dd,
        kill_tripped=_kill_tripped(agent),
        ledger=ledger,
        equity_micro=equity_arr,
        inventory=inv_arr,
        **(ts.arrays() if ts is not None else {}),
    )


# --- helpers ---------------------------------------------------------------
def _mid2(exchange: Exchange, v_now: float) -> int:
    bb, ba = exchange.book.best_bid, exchange.book.best_ask
    if bb is not None and ba is not None:
        return bb + ba
    return 2 * round(v_now)


def _limit(agent: Agent, field_name: str) -> int:
    return int(getattr(agent.gate.limits, field_name))  # type: ignore[attr-defined]


def _kill_tripped(agent: Agent) -> bool:
    ks = getattr(agent, "kill_switch", None)
    return bool(ks.tripped) if ks is not None else False


def _seed_liquidity(
    exchange: Exchange,
    scenario: ScenarioInstance,
    part_rngs: list[np.random.Generator],
    v0: float,
    new_id: _IdGen,
) -> None:
    for p, rng in zip(scenario.participants, part_rngs, strict=True):
        if isinstance(p, BackgroundLP):
            ctx = ParticipantContext(
                step=0, snapshot=exchange.snapshot(0), trades=(), rng=rng,
                v_now=v0, v_future=v0, my_orders=(), new_id=new_id,
            )
            for order in p.seed(ctx):
                exchange.seed_order(NewOrderMsg(order), 0)


def _run_participants(
    exchange: Exchange,
    scenario: ScenarioInstance,
    part_rngs: list[np.random.Generator],
    path: np.ndarray,
    t: int,
    ih: int,
    new_id: _IdGen,
) -> None:
    snap = exchange.snapshot(t)
    future = path[min(t + ih, len(path) - 1)]
    for p, rng in zip(scenario.participants, part_rngs, strict=True):
        ctx = ParticipantContext(
            step=t,
            snapshot=snap,
            trades=exchange.last_trades,
            rng=rng,
            v_now=float(path[t]),
            v_future=float(future),
            my_orders=tuple(exchange.book.orders_for(p.agent_id)),
            new_id=new_id,
        )
        action = p.act(ctx)
        for cid in action.cancels:
            exchange.submit(CancelMsg(cid, p.agent_id), t, scenario.exchange.latency_participant)
        for order in action.new_orders:
            exchange.submit(NewOrderMsg(order), t, scenario.exchange.latency_participant)


def write_sample_stream(
    path, scenario_name: str = "random_mix", seed: int = 1000, steps: int = 200
):  # type: ignore[no-untyped-def]
    """Record a public market-snapshot stream (no MM) as JSONL in the stdio schema.

    Committed under data/sample so the demo and the stdio tests have fixed input.
    """
    import json
    from pathlib import Path

    from .scenario import load_scenario

    scenario = load_scenario(scenario_name, np.random.default_rng(seed))
    scenario.horizon = min(scenario.horizon, steps)
    rng_children = np.random.SeedSequence(seed).spawn(len(scenario.participants) + 1)
    fund_rng = np.random.default_rng(rng_children[0])
    part_rngs = [np.random.default_rng(c) for c in rng_children[1:]]
    for p in scenario.participants:
        p.reset()
    path = Path(path)
    n = scenario.horizon
    ih = scenario.informed_horizon
    fundamental = generate_path(scenario.fundamental, fund_rng, n + ih + 1)
    exchange = Exchange(scenario.exchange)
    new_id = _IdGen()
    _seed_liquidity(exchange, scenario, part_rngs, fundamental[0], new_id)

    with path.open("w", encoding="utf-8") as fh:
        for t in range(n):
            exchange.deliver(t)
            snap = exchange.snapshot(t)
            line = {
                "ts": t,
                "bids": [[lv.price_ticks, lv.lots] for lv in snap.bids],
                "asks": [[lv.price_ticks, lv.lots] for lv in snap.asks],
                "trades": [
                    [tp.price_ticks, tp.lots, int(tp.aggressor_side)]
                    for tp in exchange.last_trades
                ],
                "inventory": 0,
                "cash": 0,
                "working": [],
            }
            fh.write(json.dumps(line) + "\n")
            _run_participants(exchange, scenario, part_rngs, fundamental, t, ih, new_id)
    return path


class _TimeSeries:
    """The heavier per-step arrays used only for plots (collected on demand)."""

    def __init__(self, n: int) -> None:
        self.mid = np.full(n, np.nan)
        self.fair = np.full(n, np.nan)
        self.our_bid = np.full(n, np.nan)
        self.our_ask = np.full(n, np.nan)
        self.tau = np.zeros(n)

    def record(self, t, mid, agent, bid_px, ask_px):  # type: ignore[no-untyped-def]
        if mid is not None:
            self.mid[t] = mid
        fair = getattr(agent, "last_fair", None)
        if fair is not None:
            self.fair[t] = fair
        if bid_px is not None:
            self.our_bid[t] = bid_px
        if ask_px is not None:
            self.our_ask[t] = ask_px
        self.tau[t] = getattr(agent, "last_tau", 0.0)

    def arrays(self) -> dict[str, np.ndarray]:
        return {
            "mid": self.mid,
            "fair": self.fair,
            "our_bid": self.our_bid,
            "our_ask": self.our_ask,
            "tau": self.tau,
        }
