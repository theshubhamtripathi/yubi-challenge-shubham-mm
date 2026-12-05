# AI assistance audit log

Tools used:
- An AI coding assistant (agentic IDE) for scaffolding, drafting modules and tests,
  and running the simulator while I reviewed and corrected the output.
- Standard editor, git, pytest, ruff, mypy locally.

This log is kept live. Every time a test, a limit check, a reconciliation or a
simulation run caught a mistake in generated code, I record it: what was generated,
the symptom, the root cause, the fix, and the regression test that locks it down.
I did not create bugs on purpose; these are the real ones that surfaced.

---

## 1. Risk-gate notional cap was mis-scaled, throttling every quote to one lot
- Generated: the risk gate's per-order notional check used `max_notional_micro =
  1e10`.
- Symptom: in the first end-to-end simulation the agent quoted only 1 lot per side
  and quote uptime was ~4%. Spread capture was negligible.
- Root cause: cash is held in micro tick*lot units (FEE_SCALE = 1e6). One lot at a
  price of ~10,000 ticks already costs 1e4 * 1e6 = 1e10 micro, so the cap of 1e10
  permitted exactly one lot. The constant was off by ~2 orders of magnitude.
- Fix: set the ceiling to 1e12 micro (about 100 lots at a 1e4 price) and documented
  the unit derivation inline in `risk/limits.py`.
- Regression test: `tests/invariants/test_risk_gate.py` asserts a normal quote of
  `quote_size` lots passes the gate unshrunk at a realistic price.

## 2. VPIN saturated near 1 in every regime, so toxicity never discriminated
- Generated: toxicity combined raw VPIN into a logistic with a fixed weight.
- Symptom: tau sat around 0.45 in calm *and* toxic regimes; the agent widened and
  pulled constantly and lost money even in quiet markets.
- Root cause: bulk-volume VPIN with small buckets has a high, regime-independent
  floor (median ~0.95 here) because each bucket's single bulk classification looks
  one-sided. Used raw, it is a near-constant offset, not a signal.
- Fix: use VPIN's *deviation* from a slow self-baseline (EWMA) and rebalance the
  logistic toward measured markout and the jump flag. tau now sits ~0.2 in calm and
  rises to ~0.4+ under jumps/toxic flow.
- Regression test: `tests/unit/test_toxicity.py` checks VPIN deviation is ~0 under
  balanced flow and that tau rises when markout turns adverse.

## 3. Directional skew double-counted drift and hurt PnL
- Generated: the overlay added an extra `alpha*tau` tick widening to the attacked
  side and halved its size, on top of the drift already in the micro-price fair.
- Symptom: an ablation showed turning the skew *off* improved PnL in calm, sniper
  and flash-crash scenarios.
- Root cause: the micro-price fair value already shifts both quotes toward the
  predicted drift. Adding another explicit skew widened the same side twice and the
  aggressive size cut stopped us trading into the move.
- Fix: the overlay skew now only trims size on the attacked side when tau is high;
  the directional shift is left to the fair value. Net PnL improved and the overlay
  beats the no-overlay baseline on aggregate.
- Evidence: the minus-OFI-skew row in the ablation table in `reports/summary.md`.

## 4. Matching called a private book method name
- Generated: `matching.match_order` called `book.consume_front`, but the method was
  defined as `_consume_front`.
- Symptom: `AttributeError` on the first simulated fill.
- Root cause: inconsistent public/private naming between two generated modules.
- Fix: made `consume_front` public, since it is part of the book's matching API.
- Regression test: covered by `tests/unit/test_matching.py`, which exercises a full
  sweep that consumes multiple levels.

## 5. `mm tune` used `__dict__` on a slots dataclass (found in the pre-freeze review)
- Generated: the tune command built a config variant via `{**base.__dict__, ...}`.
- Symptom: `AttributeError: 'AgentConfig' object has no attribute '__dict__'` when I
  smoke-tested every CLI command during the independent review before freezing.
- Root cause: `AgentConfig` is declared with `slots=True`, so it has no `__dict__`.
- Fix: use `dataclasses.replace(base, gamma=gamma)`, which also preserves the nested
  `RiskLimits` correctly.
- Regression test: `tests/unit/test_cli.py` covers the tune seed guard and that a config
  replace keeps the limits.
