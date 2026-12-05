"""Line-oriented stdio adapter for a tournament harness.

One JSON market snapshot per line on stdin; one JSON decision per line on stdout,
flushed immediately. Any malformed or missing field yields a safe decision
(cancel everything we can name) and a line on stderr, never a crash or an
exception that escapes (INV-08).

Snapshot line:
  {"ts": int,
   "bids": [[price_ticks, lots], ...],   # best first
   "asks": [[price_ticks, lots], ...],
   "trades": [[price_ticks, lots, aggressor], ...],  # aggressor: 1 buy, -1 sell
   "inventory": int, "cash": int,
   "working": [[order_id, side, price_ticks, lots], ...]}   # side: 1 bid, -1 ask
Decision line:
  {"cancels": [order_id, ...],
   "orders": [[side, price_ticks, lots, tif], ...]}          # tif: post_only|ioc|gtc
"""

from __future__ import annotations

import json
import sys
from typing import TextIO

from ..adapters.base import Agent
from ..core.types import (
    BookSnapshot,
    Decision,
    MarketView,
    Order,
    PriceLevel,
    Side,
    TimeInForce,
    TradePrint,
)

_TIF_OUT = {TimeInForce.POST_ONLY: "post_only", TimeInForce.IOC: "ioc", TimeInForce.GTC: "gtc"}


def _levels(raw: object) -> tuple[PriceLevel, ...]:
    out: list[PriceLevel] = []
    if isinstance(raw, list):
        for item in raw:
            price, lots = int(item[0]), int(item[1])
            if lots > 0:
                out.append(PriceLevel(price_ticks=price, lots=lots))
    return tuple(out)


def parse_view(line: str) -> MarketView:
    """Parse one snapshot line into a MarketView. Raises ValueError on bad input."""
    data = json.loads(line)
    ts = int(data["ts"])
    book = BookSnapshot(ts=ts, bids=_levels(data.get("bids")), asks=_levels(data.get("asks")))
    trades = tuple(
        TradePrint(ts=ts, price_ticks=int(t[0]), lots=int(t[1]), aggressor_side=Side(int(t[2])))
        for t in data.get("trades", [])
    )
    working = tuple(
        Order(
            order_id=int(w[0]),
            agent_id="MM",
            side=Side(int(w[1])),
            price_ticks=int(w[2]),
            lots=int(w[3]),
        )
        for w in data.get("working", [])
    )
    return MarketView(
        ts=ts,
        book=book,
        recent_trades=trades,
        inventory_lots=int(data.get("inventory", 0)),
        cash=int(data.get("cash", 0)),
        working_orders=working,
    )


def encode_decision(decision: Decision) -> str:
    orders = [
        [int(o.side), o.price_ticks, o.lots, _TIF_OUT[o.tif]] for o in decision.new_orders
    ]
    return json.dumps({"cancels": list(decision.cancels), "orders": orders})


def _safe_cancel_all(working_ids: list[int]) -> Decision:
    return Decision(cancels=tuple(working_ids), new_orders=())


def run_stdio(
    agent: Agent,
    stdin: TextIO | None = None,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> None:
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    stderr = stderr or sys.stderr
    agent.reset()
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        last_working: list[int] = []
        try:
            view = parse_view(line)
            last_working = [o.order_id for o in view.working_orders]
            decision = agent.on_tick(view)
        except Exception as exc:  # never let a bad line crash the loop (INV-08)
            stderr.write(f"bad snapshot, cancelling all: {exc}\n")
            stderr.flush()
            decision = _safe_cancel_all(last_working)
        stdout.write(encode_decision(decision) + "\n")
        stdout.flush()
