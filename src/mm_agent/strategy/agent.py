"""The market-making agent: compose estimators, quoting, overlay, risk and OMS.

Pipeline each tick: fair value -> sigma / A / k -> toxicity -> base quotes
(GLFT or AS) -> adversarial overlay (widen, floor, skew, pull, one-sided) ->
desired two-sided quote -> OMS diff -> risk gate. The gate has the final say and
can only shrink or drop orders.

Fills are inferred from inventory changes in the MarketView, so the same agent
runs unchanged against the simulator and a live tournament harness: it never
needs a private fill feed.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any

import yaml

from ..accounting.ledger import FEE_SCALE
from ..core.types import Decision, MarketView, Side
from ..oms.order_manager import OrderManager, TargetQuote
from ..risk.gate import RiskGate, RiskState
from ..risk.kill_switch import KillSwitch
from ..risk.limits import RiskLimits
from .fair_value import FairValue
from .intensity import Intensity
from .quoting import QuoteOffsets, avellaneda_stoikov, glft
from .toxicity import Toxicity
from .volatility import Volatility


@dataclass(slots=True)
class AgentConfig:
    model: str = "glft"  # "glft", "as", or "fixed"
    gamma: float = 0.08
    quote_size: int = 4
    horizon: float = 1.0  # AS time-to-terminal proxy (steps, normalised)
    fixed_half_spread: float = 3.0  # B0 baseline
    # Adversarial overlay toggles (ablations flip these; no seed-specific logic).
    use_toxicity: bool = True
    use_markout_floor: bool = True
    use_ofi_skew: bool = True
    use_pull: bool = True
    alpha_widen: float = 1.5  # spread multiplier per unit tau
    jump_premium_sigmas: float = 2.0
    tau_pull: float = 0.75
    attacked_size_cut: float = 0.5  # fraction of size kept on the attacked side
    markout_horizon: int = 5
    fee_edge_ticks: float = 0.0  # added to the spread floor (taker/maker edge)
    limits: RiskLimits = field(default_factory=RiskLimits)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AgentConfig:
        data = dict(data)
        limits_data = data.pop("limits", {})
        known = {f.name for f in fields(cls)} - {"limits"}
        kwargs = {k: v for k, v in data.items() if k in known}
        limit_known = {f.name for f in fields(RiskLimits)}
        limits = RiskLimits(**{k: v for k, v in limits_data.items() if k in limit_known})
        return cls(limits=limits, **kwargs)

    @classmethod
    def from_yaml(cls, path: str | Path) -> AgentConfig:
        return cls.from_dict(yaml.safe_load(Path(path).read_text(encoding="utf-8")))


class MMAgent:
    def __init__(self, config: AgentConfig, agent_id: str = "MM") -> None:
        self.config = config
        self.agent_id = agent_id
        self.gate = RiskGate(config.limits)
        self.oms = OrderManager(agent_id)
        self.kill_switch = KillSwitch(config.limits.kill_switch_drawdown_micro)
        self._init_estimators()
        self._reset_state()

    def _init_estimators(self) -> None:
        self.fair = FairValue()
        self.vol = Volatility()
        self.intensity = Intensity()
        self.toxicity = Toxicity()

    def _reset_state(self) -> None:
        self._prev_inventory = 0
        self._last_bid_depth: float | None = None
        self._last_ask_depth: float | None = None
        self._last_ofi = 0.0
        self._last_tau = 0.0
        self._last_fair: float | None = None
        # Pending markouts: (resolve_step, side_sign, entry_mid).
        self._markout_pending: deque[tuple[int, int, float]] = deque()

    @property
    def last_tau(self) -> float:
        return self._last_tau

    @property
    def last_fair(self) -> float | None:
        return self._last_fair

    def reset(self) -> None:
        self.gate = RiskGate(self.config.limits)
        self.oms.reset()
        self.kill_switch = KillSwitch(self.config.limits.kill_switch_drawdown_micro)
        self._init_estimators()
        self._reset_state()

    # --- main entry point --------------------------------------------------
    def on_tick(self, view: MarketView) -> Decision:
        snap = view.book
        fair = self.fair.update(snap)
        self._ingest_market(view, snap)

        if fair is None or snap.best_bid is None or snap.best_ask is None:
            # One-sided or empty book: stand down safely.
            return self._cancel_everything(view, fair)

        self._infer_fills_and_learn(view, snap, fair)

        tau = self._toxicity_score() if self.config.use_toxicity else 0.0
        self._last_tau = tau
        self._last_fair = fair
        offsets = self._base_offsets(view.inventory_lots)
        target = self._build_target(view, snap, fair, offsets, tau)
        self._record_quote_depths(snap, target)

        decision = self.oms.reconcile(view, target)
        return self._apply_risk(view, snap, fair, decision)

    # --- estimator plumbing ------------------------------------------------
    def _ingest_market(self, view: MarketView, snap) -> None:  # type: ignore[no-untyped-def]
        mid = snap.mid_ticks
        if mid is None:
            return
        self.vol.update(mid)
        ofi = self.fair.last_ofi  # computed inside fair.update() this tick
        self._last_ofi = ofi
        self.toxicity.observe_ofi(ofi)
        for trade in view.recent_trades:
            self.toxicity.observe_trade(trade.lots, mid)
        self._resolve_markouts(view.ts, mid)

    def _infer_fills_and_learn(self, view: MarketView, snap, fair: float) -> None:  # type: ignore[no-untyped-def]
        mid = snap.mid_ticks
        assert mid is not None
        delta_inv = view.inventory_lots - self._prev_inventory
        bid_filled = delta_inv > 0
        ask_filled = delta_inv < 0
        if self._last_bid_depth is not None:
            self.intensity.observe(self._last_bid_depth, bid_filled)
        if self._last_ask_depth is not None:
            self.intensity.observe(self._last_ask_depth, ask_filled)
        if delta_inv != 0:
            side_sign = 1 if delta_inv > 0 else -1
            resolve = view.ts + self.config.markout_horizon
            self._markout_pending.append((resolve, side_sign, mid))
        self._prev_inventory = view.inventory_lots

    def _resolve_markouts(self, now: int, mid: float) -> None:
        while self._markout_pending and self._markout_pending[0][0] <= now:
            _, side_sign, entry_mid = self._markout_pending.popleft()
            # Positive markout = favourable; a buy wants the mid to rise afterwards.
            markout = side_sign * (mid - entry_mid)
            self.toxicity.observe_markout(markout)

    def _toxicity_score(self) -> float:
        return self.toxicity.score(self._last_ofi, self.vol.jump_flag)

    # --- quoting -----------------------------------------------------------
    def _base_offsets(self, inventory_lots: int) -> QuoteOffsets:
        cfg = self.config
        q_units = inventory_lots / cfg.quote_size
        sigma = max(self.vol.sigma, 1e-6)
        if cfg.model == "fixed":
            return QuoteOffsets(cfg.fixed_half_spread, cfg.fixed_half_spread)
        if cfg.model == "as":
            return avellaneda_stoikov(q_units, sigma, self.intensity.k, cfg.gamma, cfg.horizon)
        return glft(q_units, sigma, self.intensity.k, cfg.gamma, self.intensity.a)

    def _build_target(
        self, view: MarketView, snap, fair: float, offsets: QuoteOffsets, tau: float
    ) -> TargetQuote:  # type: ignore[no-untyped-def]
        cfg = self.config
        delta_bid = offsets.delta_bid
        delta_ask = offsets.delta_ask

        if cfg.use_toxicity:
            widen = 1.0 + cfg.alpha_widen * tau
            delta_bid *= widen
            delta_ask *= widen
        if self.vol.jump_flag:
            premium = cfg.jump_premium_sigmas * self.vol.sigma
            delta_bid += premium
            delta_ask += premium

        floor = self._spread_floor()
        delta_bid = max(delta_bid, floor)
        delta_ask = max(delta_ask, floor)

        bid_lots = cfg.quote_size
        ask_lots = cfg.quote_size
        # The micro-price fair already shifts both quotes toward the predicted drift,
        # so the overlay skew only trims size on the side the toxic flow is attacking
        # (cutting adverse fills) rather than re-widening it, which double-counts drift.
        if cfg.use_ofi_skew and tau > 0.5:
            drift = fair - (snap.mid_ticks or fair)
            if drift > 0:  # buyers pressing: our ask is the exposed side
                ask_lots = max(1, int(round(ask_lots * cfg.attacked_size_cut)))
            elif drift < 0:
                bid_lots = max(1, int(round(bid_lots * cfg.attacked_size_cut)))

        bid_price: int | None = round(fair - delta_bid)
        ask_price: int | None = round(fair + delta_ask)
        if bid_price is not None and ask_price is not None and bid_price >= ask_price:
            ask_price = bid_price + 1  # keep a strictly positive spread

        # Pull the exposed side(s) under stress.
        if cfg.use_pull:
            if self.vol.jump_flag:
                bid_price = ask_price = None
            elif tau > cfg.tau_pull:
                drift = fair - (snap.mid_ticks or fair)
                if drift >= 0:
                    ask_price = None
                if drift <= 0:
                    bid_price = None

        # One-sided mode at the soft limit: quote only the reducing side.
        if view.inventory_lots >= cfg.limits.soft_limit:
            bid_price = None
        elif view.inventory_lots <= -cfg.limits.soft_limit:
            ask_price = None

        return TargetQuote(
            bid_price=bid_price, bid_lots=bid_lots, ask_price=ask_price, ask_lots=ask_lots
        )

    def _record_quote_depths(self, snap, target: TargetQuote) -> None:  # type: ignore[no-untyped-def]
        mid = snap.mid_ticks
        if mid is None:
            self._last_bid_depth = self._last_ask_depth = None
            return
        self._last_bid_depth = (mid - target.bid_price) if target.bid_price is not None else None
        self._last_ask_depth = (target.ask_price - mid) if target.ask_price is not None else None

    def _spread_floor(self) -> float:
        cfg = self.config
        floor = 1.0 + cfg.fee_edge_ticks
        if cfg.use_markout_floor:
            # Never quote inside our own measured adverse selection.
            adverse = max(0.0, -self.toxicity._markout_ewma)
            floor = max(floor, adverse + cfg.fee_edge_ticks)
        return floor

    # --- risk --------------------------------------------------------------
    def _apply_risk(self, view: MarketView, snap, fair: float, decision: Decision) -> Decision:  # type: ignore[no-untyped-def]
        mid2 = snap.best_bid + snap.best_ask
        equity = view.cash + view.inventory_lots * mid2 * (FEE_SCALE // 2)
        tripped = self.kill_switch.update(equity)
        state = self._risk_state(view, fair)
        return self.gate.filter(decision, state, tripped)

    def _risk_state(self, view: MarketView, fair: float) -> RiskState:
        bids = [o for o in view.working_orders if o.side is Side.BUY]
        asks = [o for o in view.working_orders if o.side is Side.SELL]
        return RiskState(
            inventory=view.inventory_lots,
            open_bid_lots=sum(o.lots for o in bids),
            open_ask_lots=sum(o.lots for o in asks),
            our_resting_bid_px=max((o.price_ticks for o in bids), default=None),
            our_resting_ask_px=min((o.price_ticks for o in asks), default=None),
            fair_value_ticks=fair,
            data_age_steps=0,
            working_order_ids=tuple(o.order_id for o in view.working_orders),
        )

    def _cancel_everything(self, view: MarketView, fair: float | None) -> Decision:
        state = RiskState(
            inventory=view.inventory_lots,
            open_bid_lots=0,
            open_ask_lots=0,
            our_resting_bid_px=None,
            our_resting_ask_px=None,
            fair_value_ticks=float("nan") if fair is None else fair,
            data_age_steps=0,
            working_order_ids=tuple(o.order_id for o in view.working_orders),
        )
        return self.gate.filter(Decision(), state, self.kill_switch.tripped)
