"""Inbound exchange messages and their latency-delayed delivery.

An action sent at step t is delivered to the book at t + latency. This is what
makes stale-quote sniping real: the agent's refreshed quotes take `latency`
steps to land, so a fast taker can hit the old ones right after a jump.
"""

from __future__ import annotations

from dataclasses import dataclass

from .types import Order


@dataclass(frozen=True, slots=True)
class NewOrderMsg:
    order: Order


@dataclass(frozen=True, slots=True)
class CancelMsg:
    order_id: int
    agent_id: str


Message = NewOrderMsg | CancelMsg


@dataclass(frozen=True, slots=True)
class ScheduledMessage:
    arrival_step: int
    seq: int  # submission order, to keep delivery deterministic within a step
    message: Message
