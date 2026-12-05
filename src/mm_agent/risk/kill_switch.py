"""A latching drawdown kill switch.

Tracks the high-water mark of account equity. Once the drawdown from that peak
exceeds the limit it trips, and it never un-trips for the rest of the episode:
the agent goes flatten-only (INV-07).
"""

from __future__ import annotations


class KillSwitch:
    __slots__ = ("drawdown_limit_micro", "_peak_equity", "_tripped", "_seeded")

    def __init__(self, drawdown_limit_micro: int) -> None:
        self.drawdown_limit_micro = drawdown_limit_micro
        self._peak_equity = 0
        self._tripped = False
        self._seeded = False

    @property
    def tripped(self) -> bool:
        return self._tripped

    def update(self, equity_micro: int) -> bool:
        """Feed the latest equity; return whether the switch is (now) tripped."""
        if not self._seeded:
            self._peak_equity = equity_micro
            self._seeded = True
        if equity_micro > self._peak_equity:
            self._peak_equity = equity_micro
        drawdown = self._peak_equity - equity_micro
        if drawdown >= self.drawdown_limit_micro:
            self._tripped = True  # latched: stays True regardless of later recovery
        return self._tripped
