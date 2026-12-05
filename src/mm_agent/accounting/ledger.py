"""Cash, inventory and PnL for our agent, in exact integer micro-units.

Everything is held in micro tick*lot units (FEE_SCALE per tick*lot) so cash stays
integer and the full account reconciles against a replay of the fill log to the
integer (INV-06). The mid is passed as `mid2` = best_bid + best_ask (twice the
mid, always an integer), which keeps the mid-based decomposition terms integer
too because FEE_SCALE is even.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..core.types import Fill, Side

FEE_SCALE = 1_000_000  # micro-units per tick*lot; even, so half-ticks stay integer
_HALF = FEE_SCALE // 2


@dataclass(slots=True)
class OwnFill:
    """One of our fills, recorded for reconciliation and markout analysis."""

    ts: int
    side: Side
    price_ticks: int
    lots: int
    mid2_at_fill: int
    is_maker: bool


class Ledger:
    def __init__(
        self,
        agent_id: str,
        maker_rebate_per_lot: int = 0,
        taker_fee_per_lot: int = 0,
    ) -> None:
        self.agent_id = agent_id
        self.maker_rebate_per_lot = maker_rebate_per_lot
        self.taker_fee_per_lot = taker_fee_per_lot
        self.cash_micro = 0
        self.inventory = 0
        self.fees_micro = 0  # signed: rebates positive, taker fees negative
        self.spread_capture_micro = 0
        self.own_fills: list[OwnFill] = []

    def on_fill(self, fill: Fill, mid2_at_fill: int) -> None:
        """Apply one fill that involves us. Self-trades never reach here (INV-03)."""
        is_maker = fill.maker_agent == self.agent_id
        is_taker = fill.taker_agent == self.agent_id
        if is_maker and is_taker:
            raise ValueError("self-trade reached the ledger; matching STP failed")
        if not (is_maker or is_taker):
            return
        our_side = fill.aggressor_side.opposite if is_maker else fill.aggressor_side

        notional = fill.price_ticks * fill.lots * FEE_SCALE
        if our_side is Side.BUY:
            self.inventory += fill.lots
            self.cash_micro -= notional
            edge = (mid2_at_fill - 2 * fill.price_ticks) * fill.lots * _HALF
        else:
            self.inventory -= fill.lots
            self.cash_micro += notional
            edge = (2 * fill.price_ticks - mid2_at_fill) * fill.lots * _HALF
        self.spread_capture_micro += edge

        if is_maker:
            credit = self.maker_rebate_per_lot * fill.lots
            self.cash_micro += credit
            self.fees_micro += credit
        else:
            debit = self.taker_fee_per_lot * fill.lots
            self.cash_micro -= debit
            self.fees_micro -= debit

        self.own_fills.append(
            OwnFill(
                ts=fill.ts,
                side=our_side,
                price_ticks=fill.price_ticks,
                lots=fill.lots,
                mid2_at_fill=mid2_at_fill,
                is_maker=is_maker,
            )
        )

    def mark_to_market(self, mid2_final: int) -> int:
        """Total account value in micro-units: cash plus inventory marked at the mid."""
        return self.cash_micro + self.inventory * mid2_final * _HALF

    def decomposition(self, mid2_final: int) -> dict[str, int]:
        """PnL split whose terms sum exactly to the mark-to-market total.

        spread_capture: edge earned/paid versus the mid at each execution.
        fees:           maker rebates minus taker fees.
        inventory_pnl:  the remainder — holding PnL as the mid moved.
        """
        total = self.mark_to_market(mid2_final)
        inventory_pnl = total - self.spread_capture_micro - self.fees_micro
        return {
            "total": total,
            "spread_capture": self.spread_capture_micro,
            "fees": self.fees_micro,
            "inventory_pnl": inventory_pnl,
        }

    @staticmethod
    def replay(
        agent_id: str,
        maker_rebate_per_lot: int,
        taker_fee_per_lot: int,
        fills: list[OwnFill],
    ) -> tuple[int, int]:
        """Recompute (cash_micro, inventory) from a fill log, independently."""
        cash = 0
        inv = 0
        for f in fills:
            notional = f.price_ticks * f.lots * FEE_SCALE
            if f.side is Side.BUY:
                inv += f.lots
                cash -= notional
            else:
                inv -= f.lots
                cash += notional
            cash += maker_rebate_per_lot * f.lots if f.is_maker else -taker_fee_per_lot * f.lots
        return cash, inv
