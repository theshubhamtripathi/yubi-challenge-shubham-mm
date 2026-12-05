# Defense notes

For me to master before the interview. First person, because I have to defend every
line.

## 1. Ninety-second pitch

I built a market maker that quotes two sides, prices its quotes off a micro-price fair
value with an order-flow drift term, and sizes its spread with the GLFT closed form so
the spread and the inventory skew both come from one risk-aversion parameter. On top of
that sits an adversarial overlay: I measure toxicity from VPIN deviation, realised
markout and a jump detector, widen with it, never quote inside my own measured adverse
selection, and pull the exposed side under a jump. A risk gate is the final authority -
it only ever shrinks or drops orders, enforces a worst-case inventory cap that counts
resting and in-flight orders, and latches a drawdown kill switch. Everything that decides
a fill is integer, so the ledger reconciles to the integer and I can prove the
invariants. Against fixed-spread, Avellaneda-Stoikov and plain-GLFT baselines on
out-of-sample seeds, the full agent has the best aggregate PnL and the least adverse
selection, and it beats them in every toxic regime, which is what the live tournament
round is about.

## 2. Architecture

See the diagram in `docs/ARCHITECTURE.md`. Pipeline: fair value -> sigma/A/k -> toxicity
-> GLFT/AS base quotes -> overlay -> OMS -> risk gate -> exchange -> ledger -> auditor.

## 3. Twenty-minute code tour (open in this order)

1. `core/types.py` - integer ticks/lots, the frozen types. Set the units story first.
2. `book/order_book.py` + `book/matching.py` - price-time priority, IOC/post-only, STP.
3. `accounting/ledger.py` - integer cash/inventory/fees, decomposition, replay.
4. `risk/gate.py` + `risk/kill_switch.py` - the final authority and the latch.
5. `strategy/quoting.py` - GLFT and AS, with the limit tests next to them.
6. `strategy/fair_value.py`, `volatility.py`, `intensity.py`, `toxicity.py` - estimators.
7. `strategy/agent.py` - how the overlay composes the pieces.
8. `sim/runner.py` - the episode loop, latency, the in-flight worst-case accounting.
9. `analysis/stats.py` + `report/html.py` - how the numbers are produced.
10. `tests/invariants/` and `tests/property/` - the invariant proofs.

## 4. Thirty likely questions

1. **Why GLFT over AS?** GLFT targets the infinite-horizon problem directly and gives an
   inventory-aware asymmetric quote with no terminal-time artifact; AS carries a (T-t)
   term that is awkward for a continuous trading session. I keep AS as a baseline so the
   benchmark shows what GLFT buys.
2. **How are A and k estimated, and with few fills?** I log each quoted depth and whether
   it traded, bucket by depth, and fit log lambda = log A - k*delta by weighted least
   squares, refit periodically. With thin data I shrink A and k toward priors by
   effective sample size and clamp k to a band, so a cold start quotes sanely.
3. **VPIN's criticism?** Andersen-Bondarenko showed VPIN's predictive power is sensitive
   to bucketing and can be mechanical. I never use it alone: I use its deviation from a
   slow self-baseline (its absolute level is a high, regime-independent floor) and combine
   it with realised markout, which is the direct measurement of adverse selection.
4. **Why worst-case inventory?** A naive cap on realised inventory lets simultaneous fills
   of several resting orders blow through the limit. I cap `inventory + sum(resting and
   in-flight bid lots)` and the short mirror, so the limit holds even if everything fills
   at once. The ablation test shows the naive cap breaching Q_max.
5. **How do you avoid overfitting?** No lookup tables, no seed logic, no tuning to the
   test set. Baselines and ablations are the same code with flags flipped. Seed splits are
   enforced in code: `mm tune` refuses seeds >= 200; reporting uses >= 1000. Scenarios are
   sampled from parameter ranges, never fixed paths.
6. **What if latency doubles?** More stale-quote risk. The jump detector and the pull
   logic already cover the worst case (a jump during the latency window); doubling latency
   widens the effective spread the sniper needs. I can show it: set `latency_agent` up and
   re-run `sniper`. Spread should widen and markout should stay bounded.
7. **What if an opponent learns our skew?** The skew is driven by inventory and measured
   order flow, not a fixed pattern, so it is not a constant to exploit. The spread floor at
   measured adverse selection keeps me out of a penny war even against a learner. If an
   opponent consistently picks me off, markout turns negative and the floor widens me out
   of that trade automatically.
8. **Why Python?** An 18-hour budget rewards iteration speed; the hot path is integer and
   measured (p50/p99/p999 in the report), not assumed. The 10x path is a Rust/PyO3 core.
9. **What breaks at 10x?** The per-event Python loop and dict-based book updates. Remedy:
   an array-of-levels book and a Rust core for `book/` and `quoting.py` via PyO3,
   multi-symbol sharding, and a lock-free inbound queue.
10. **How is PnL decomposed?** Into spread capture (edge vs the mid at each fill), fees,
    and inventory PnL as the remainder; the three sum to the mark-to-market total by
    construction, and the ledger reconciles against a replay to the integer.
11. **What does the Sharpe mean here?** Per-step PnL mean/std scaled by sqrt(steps). It is
    a within-episode risk-adjusted number, not annualised; I report it to compare
    strategies on the same horizon, not as a live trading claim.
12. **Why integer ticks and lots?** Floats drift and make exact reconciliation
    impossible. Floats live only in estimators.
13. **How does the kill switch work?** It tracks peak equity; once drawdown exceeds the
    limit it latches and the agent is flatten-only for the rest of the episode. Tested.
14. **What is the spread floor exactly?** `max(1 tick + fee edge, measured adverse
    selection)`. I never quote inside the markout I am actually paying.
15. **How do you detect jumps?** Absolute return over a bipower-variation estimate of
    local vol; bipower is robust to the jump itself, so the threshold is not inflated by
    the event it is trying to catch.
16. **How does the OMS keep queue priority?** It leaves a resting order in place when the
    target price is within a tick and the size is within tolerance, and only cancel/replaces
    on a real move. That also cuts the message rate.
17. **How do you prevent self-trades?** The gate forbids a new order crossing our own
    resting order, and the matching engine cancels a same-agent resting order rather than
    trade against it. No self-trade is ever recorded.
18. **What is the micro-price?** `Pa*I + Pb*(1-I)` with `I = Qb/(Qb+Qa)` over the top K
    levels, capped, so a deep spoof layer cannot drag it.
19. **How is OFI computed?** Cont-Kukanov-Stoikov over the best level; its coefficient on
    future mid changes is learned online by recursive least squares with a forgetting
    factor, clamped, and zero until warm.
20. **What happens on bad or stale input?** The gate fails safe to cancel-all on any NaN,
    inf or stale-data condition; the stdio adapter turns any malformed line into a safe
    cancel and a stderr note. Both are tested, including a fuzz test.
21. **How do you know the book never crosses?** A property test runs random order streams
    and asserts the book is never crossed and no resting lot goes non-positive.
22. **Why does Ours lose in high_vol vs plain GLFT?** That regime has volatility but no
    toxic flow, so staying in and capturing the wide spread pays; my defensive pulling
    costs that upside. I report it honestly; the net across regimes is still best.
23. **How big is the agent's edge, statistically?** Paired bootstrap CI of Ours minus each
    baseline on matched seeds, plus a Wilcoxon signed-rank test; see `reports/summary.md`.
24. **What is the message throttle for?** To bound order-to-trade ratio and model a real
    exchange message budget; the auditor fails the run if it is exceeded.
25. **How do you handle a race between a fill and a cancel?** Working orders come from the
    view each tick (resting plus in-flight), so a fill that lands before a cancel is simply
    reflected as reduced inventory next tick; the gate re-solves from the true state.
26. **Could the agent deadlock quoting one-sided?** At the soft inventory limit it quotes
    only the reducing side by design, to bring inventory home; it resumes two-sided once
    back inside the band.
27. **Why a regime-switching fundamental?** To produce calm, volatile and stressed periods
    within one episode so the agent is tested across conditions, not one vol level.
28. **Is the simulator biased toward the agent?** No - the agent has strictly higher
    latency than participants, so snipers and informed traders get the first move after a
    jump. That is the realistic disadvantage.
29. **What would you add with another day?** Queue-position-aware replace logic, a second
    instrument with cross-hedging, and the Rust core.
30. **Where would it fail in production?** Unmodelled microstructure (hidden/iceberg
    orders, auctions, fee tiers), and a regime the toxicity signals were not validated on.
    I would gate live deployment behind the same invariants and a hard loss limit.

## 5. Live-change drills

Each is a one-line edit to `configs/agent.yaml` then `make run-local` (or `mm run`).

- **Halve Q_max:** `limits.q_max: 20`. Mean |q| and max drawdown fall; fill rate drops.
- **Add a taker fee:** `limits.taker_fee_per_lot` and `fee_edge_ticks`. The spread floor
  widens by the fee edge; IOC unwinds (if enabled) become rarer.
- **Double latency:** scenario `exchange.latency_agent`. Re-run `sniper`; spread widens,
  markout stays bounded.
- **Forbid crossing the spread:** already enforced (post-only + gate). To make us pure
  passive, keep `use_pull` and ensure no IOC unwind.
- **Add a second instrument:** not built; described in weaknesses and Q29.
- **Turn the toxicity layer off:** `use_toxicity: false`. Spread narrows; adverse
  selection (markout) worsens in `informed_heavy` - that is the layer's value.
- **Change tick size:** prices are integer ticks already; a different tick is a data
  scaling choice, not a code change, since nothing assumes tick = 1 unit of value.

## 6. Where it is weakest, honestly

- The toxicity weights are set by reasoning and validated on train seeds, not fully
  optimised; a learned classifier on labelled toxic episodes would likely do better.
- In trending, non-toxic markets inventory PnL dominates and the agent bleeds with the
  trend like any inventory-limited maker; the drift term helps but does not eliminate it.
- Pure-Python throughput caps the event rate; the Rust core is the known next step.
