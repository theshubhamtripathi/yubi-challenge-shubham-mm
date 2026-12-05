"""Per-step invariant checks. The runner calls this every step, in tests and in
`make run`, so any breach fails the run loudly rather than silently trading on.
"""

from __future__ import annotations

from dataclasses import dataclass


class AuditError(AssertionError):
    """Raised when a safety invariant is violated during a run."""


@dataclass(slots=True)
class StepAudit:
    step: int
    inventory: int
    open_bid_lots: int
    open_ask_lots: int
    our_bid_px: int | None
    our_ask_px: int | None
    book_crossed: bool
    messages_this_step: int
    kill_tripped: bool
    new_order_increases_risk: bool


class RuntimeAuditor:
    def __init__(self, q_max: int, throttle: int) -> None:
        self.q_max = q_max
        self.throttle = throttle

    def check(self, a: StepAudit) -> None:
        if abs(a.inventory) > self.q_max:  # INV-01
            raise AuditError(f"step {a.step}: |inventory| {a.inventory} exceeds Q_max {self.q_max}")
        # INV-01 strengthened: the cap holds even if every resting order fills at once.
        if a.inventory + a.open_bid_lots > self.q_max:
            raise AuditError(
                f"step {a.step}: worst-case long {a.inventory + a.open_bid_lots} > Q_max"
            )
        if a.inventory - a.open_ask_lots < -self.q_max:
            raise AuditError(
                f"step {a.step}: worst-case short {a.inventory - a.open_ask_lots} < -Q_max"
            )
        if a.our_bid_px is not None and a.our_ask_px is not None and a.our_bid_px >= a.our_ask_px:
            raise AuditError(f"step {a.step}: self-cross bid {a.our_bid_px} >= ask {a.our_ask_px}")
        if a.book_crossed:  # INV-05
            raise AuditError(f"step {a.step}: book is crossed after matching")
        if a.messages_this_step > self.throttle:  # INV-11
            raise AuditError(
                f"step {a.step}: {a.messages_this_step} messages exceed throttle {self.throttle}"
            )
        if a.kill_tripped and a.new_order_increases_risk:  # INV-07
            raise AuditError(f"step {a.step}: risk-increasing order sent after kill switch tripped")
