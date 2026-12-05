"""The RuntimeAuditor raises on each invariant breach it is responsible for."""

from __future__ import annotations

import pytest

from mm_agent.sim.auditor import AuditError, RuntimeAuditor, StepAudit

AUD = RuntimeAuditor(q_max=40, throttle=10)


def _audit(**kw):
    base = {
        "step": 0,
        "inventory": 0,
        "open_bid_lots": 0,
        "open_ask_lots": 0,
        "our_bid_px": None,
        "our_ask_px": None,
        "book_crossed": False,
        "messages_this_step": 0,
        "kill_tripped": False,
        "new_order_increases_risk": False,
    }
    base.update(kw)
    return StepAudit(**base)


def test_clean_step_passes():
    AUD.check(_audit(inventory=10, our_bid_px=99, our_ask_px=101))


@pytest.mark.parametrize(
    "kw",
    [
        {"inventory": 41},  # INV-01 realised
        {"inventory": 30, "open_bid_lots": 20},  # INV-01 worst-case long
        {"inventory": -30, "open_ask_lots": 20},  # INV-01 worst-case short
        {"our_bid_px": 101, "our_ask_px": 100},  # INV-03 self-cross
        {"book_crossed": True},  # INV-05
        {"messages_this_step": 11},  # INV-11
        {"kill_tripped": True, "new_order_increases_risk": True},  # INV-07
    ],
)
def test_each_breach_raises(kw):
    with pytest.raises(AuditError):
        AUD.check(_audit(**kw))
