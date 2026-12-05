"""A discrete step clock. One episode advances it from 0 to horizon-1."""

from __future__ import annotations


class Clock:
    __slots__ = ("step", "horizon")

    def __init__(self, horizon: int) -> None:
        if horizon <= 0:
            raise ValueError(f"horizon must be positive, got {horizon}")
        self.step = 0
        self.horizon = horizon

    def tick(self) -> int:
        self.step += 1
        return self.step

    @property
    def done(self) -> bool:
        return self.step >= self.horizon
