# Architecture

## Execution flow

```
market data (BookSnapshot, trades)
      |
      v
  fair value        micro-price (imbalance-weighted) + beta*OFI, beta learned by RLS
      |
      v
  sigma / A / k     EWMA vol + jump detector; fill-intensity WLS fit lambda = A e^{-k d}
      |
      v
  toxicity tau      VPIN deviation + markout EWMA + |OFI| z + jump, via a logistic
      |
      v
  base quotes       GLFT closed form (default) or Avellaneda-Stoikov
      |
      v
  adversarial       widen by (1 + alpha*tau), jump premium, spread floor >= measured
  overlay           adverse selection, size-lean on the attacked side, pull under stress,
      |             one-sided mode at the soft inventory limit
      v
  OMS               diff desired quote vs resting + in-flight orders; cancel/replace only
      |             on a price move or size change, preserving queue priority
      v
  risk gate         FINAL AUTHORITY: worst-case inventory, price band, notional, throttle,
      |             self-cross prevention, stale/NaN fail-safe, latched kill switch
      v
  exchange          latency-delayed delivery, price-time priority matching
      |
      v
  fills -> ledger (exact integer cash/inventory/fees) -> RuntimeAuditor (per-step invariants)
```

Each strategy stage is a pure function of the previous stage's output plus its own
state, with no I/O, so the pipeline is easy to test and to reason about.

## Module map

- `core/` — frozen value types (`Order`, `Fill`, `BookSnapshot`, `MarketView`,
  `Decision`), latency-delayed messages, step clock. Integer ticks and lots.
- `book/` — `order_book.py` (tick-indexed FIFO ladder, incremental best-of-book) and
  `matching.py` (price-time priority, IOC, post-only, self-trade prevention).
- `accounting/` — `ledger.py`: integer micro tick*lot cash, inventory, fees, PnL
  decomposition, and an independent replay for reconciliation (INV-06).
- `risk/` — `gate.py` (the final authority, only ever shrinks or drops orders),
  `limits.py` (config), `kill_switch.py` (latching drawdown trip).
- `oms/` — `order_manager.py`: queue-preserving diff of desired quote vs working orders.
- `strategy/` — `fair_value.py`, `volatility.py`, `intensity.py`, `toxicity.py`,
  `quoting.py` (AS, GLFT), `agent.py` (composes the pipeline; implements `Agent`).
- `sim/` — `fundamental.py` (regime-switching jump diffusion), `exchange.py`
  (latency queue + matching), `participants/` (noise, LP, momentum, informed, sniper,
  spoofer, pinger, competing MM), `scenario.py` (YAML range sampling), `runner.py`
  (episode loop + metrics), `auditor.py` (per-step invariant checks).
- `adapters/` — `base.py` (the `Agent` protocol every harness uses), `jsonl_stdio.py`
  (tournament stdio transport), `sim_adapter.py` (baseline/ablation config variants).
- `analysis/` — `stats.py` (bootstrap CIs, Wilcoxon), `metrics.py`, `markouts.py`,
  `study.py` (the benchmark run).
- `report/` — `plots.py`, `html.py` (self-contained HTML + markdown summary).

## Key design choices

- **Integers where money is decided.** Prices, sizes and cash are integers; floats live
  only in estimators and never decide a fill. This is what makes exact reconciliation
  possible.
- **Worst-case inventory.** The gate counts resting *and* in-flight orders, so the
  inventory cap holds even if every order fills at once. The in-flight count is why the
  `MarketView` carries orders not yet acknowledged.
- **Fills inferred from the view.** The agent reads fills from inventory changes in the
  `MarketView`, so the identical agent runs against the simulator and a live stdio
  harness with no private fill feed.
- **Config-only baselines and ablations.** B0/B1/B2 and every ablation are the same code
  path with flags flipped, so there is no separately tuned variant to overfit.
