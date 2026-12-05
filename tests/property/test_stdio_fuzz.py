"""INV-08: the stdio adapter never crashes on bad input and always emits a decision.

Garbage, truncated JSON and extreme values must yield a safe cancel-all line on
stdout and a note on stderr, with no exception escaping the loop.
"""

from __future__ import annotations

import io
import json

from hypothesis import given, settings
from hypothesis import strategies as st

from mm_agent.adapters.jsonl_stdio import run_stdio
from mm_agent.strategy.agent import AgentConfig, MMAgent


def _run(lines: list[str]) -> list[str]:
    agent = MMAgent(AgentConfig())
    out = io.StringIO()
    err = io.StringIO()
    run_stdio(agent, stdin=io.StringIO("\n".join(lines)), stdout=out, stderr=err)
    return [ln for ln in out.getvalue().splitlines() if ln]


_line_text = st.text(alphabet=st.characters(blacklist_characters="\n\r"), max_size=80)


@settings(max_examples=200)
@given(st.lists(_line_text, min_size=1, max_size=10))
def test_arbitrary_text_never_crashes(lines):
    # Non-empty lines each produce exactly one decision line; no exception escapes.
    non_empty = [ln for ln in lines if ln.strip()]
    produced = _run(lines)
    assert len(produced) == len(non_empty)


def _snapshot(**extra) -> str:
    base = {"ts": 0, "bids": [[99, 5]], "asks": [[101, 5]], "inventory": 0, "cash": 0,
            "working": []}
    base.update(extra)
    return json.dumps(base)


def test_valid_snapshot_then_garbage_then_valid():
    good = _snapshot()
    lines = [good, "{truncated", "not json at all", good]
    out = _run(lines)
    assert len(out) == 4  # every line answered, including the two bad ones


def test_extreme_values_are_handled():
    line = _snapshot(
        ts=1, bids=[[1, 999_999_999]], asks=[[2_000_000_000, 1]], inventory=-5,
        working=[[7, 1, 1, 3]],
    )
    out = _run([line])
    assert len(out) == 1
