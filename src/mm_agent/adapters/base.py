"""The protocol every harness talks through.

A harness hands the agent a MarketView each tick and receives a Decision. The
same protocol is used by the in-process simulator and by the line-oriented stdio
adapter used for the tournament, so the strategy code is unaware of transport.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from ..core.types import Decision, MarketView


@runtime_checkable
class Agent(Protocol):
    def on_tick(self, view: MarketView) -> Decision:
        """Return the orders to cancel and place in response to this market view."""
        ...

    def reset(self) -> None:
        """Clear per-episode state so one agent instance can run many episodes."""
        ...
