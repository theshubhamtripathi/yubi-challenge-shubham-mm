**Submission Header:** Problem 3 – Adversarial Market-Making Agent
**Candidate Name:** Shubham Tripathi
**Institution & Roll Identifier:** Vellore Institute of Technology, Bhopal | 23BCE11262
**GitHub Repository Link:** https://github.com/theshubhamtripathi/yubi-challenge-shubham-mm
**Target Commit Hash:** 7d64993991112dadd8e3c5344c629e1bf53c351f (code freeze; the next commit only fills in this line)

## 1. Problem Definition
Build a market-making agent that quotes two sides, earns the spread, controls inventory
and survives toxic flow, while staying provably within safety limits under unseen inputs
and against live opposing agents in a tournament.

## 2. Solution Approach with usecase
Operator view: `make run` gives a results table and HTML report in under three minutes;
change any knob in `configs/agent.yaml` and re-run; plug into a tournament with
`mm play-stdio` (one JSON snapshot per line in, one decision out). Each tick the agent
computes a fair value, estimates volatility, fill intensity and a toxicity score, prices a
base quote, applies an adversarial overlay, then passes a risk gate that can only shrink
or drop orders. I chose a layered pipeline so every decision is a pure, testable function,
and the risk gate is a single final authority. Trade-off: more modules, each small and
independently verified.

## 3. User Interface Design
A CLI (`mm run|bench|report|play-stdio|tune`) prints readable tables and returns exit code
1 if any invariant is violated, 0 otherwise. `reports/report.html` is one self-contained
file (base64 images, no CDN) with the results table and CIs, PnL distribution, an example
episode, spread-vs-toxicity, markout curves and a PnL decomposition.

## 4. System Architecture & Technical Approach
Fair value is the imbalance-weighted micro-price `Pa·I + Pb·(1−I)`, `I=Qb/(Qb+Qa)` over
the top levels (capped, so spoof depth cannot drag it), plus `β·OFI` where OFI follows
Cont–Kukanov–Stoikov and β is learned online by recursive least squares. Volatility is an
EWMA of squared tick returns; a bipower-variation jump detector raises a cooldown flag.
Fill intensity `λ(δ)=A e^{−kδ}` is fit by weighted least squares over depth buckets,
shrunk to priors when thin. Toxicity τ combines VPIN deviation (bulk-volume via `erf`),
realised markout, an OFI z-score and the jump flag through a logistic. Base quotes use the GLFT closed form (inventory-aware, infinite-horizon), with
Avellaneda–Stoikov as a baseline. The overlay widens by `(1+α·τ)`, floors the spread at
measured adverse selection, leans size off the attacked side, and pulls the exposed side
under a jump. Integer ticks/lots everywhere a fill is decided and an integer ledger —
chosen so PnL reconciles exactly.

## 5. Invariants, Concurrency & Edge Conditions
A `RuntimeAuditor` checks every step. INV-01 inventory within Q_max even if all resting
*and in-flight* orders fill (worst-case cap); INV-02 the gate is monotone (only shrinks or
drops); INV-03 no self-cross or self-trade; INV-04 no double fill; INV-05 book never
crossed, FIFO holds; INV-06 cash+q·mark reconciles to a fill-log replay, to the integer,
and the PnL decomposition sums to total; INV-07 the kill switch latches; INV-08 NaN,
stale or malformed input fails safe to cancel-all; INV-09 whole ticks/lots within a price
band; INV-10 same seed+config is byte-identical; INV-11 message throttle and
order-to-trade ceiling hold. Each has a dedicated unit, property (hypothesis) or scenario
test. Adversaries tested: informed, sniper, spoofer, pinger, competing maker, flash
crash, regime switch, thin book. The agent has higher latency than participants, so
stale-quote sniping is real; the OMS reads working orders (resting plus unacknowledged)
each tick, so a fill/cancel race re-solves from true state.

## 6. Empirical Benchmarks & Performance Metrics
On test seeds (>=1000) across 11 regimes, the full agent has the best aggregate mean PnL
and least adverse selection of the four strategies (B0 fixed, B1 AS, B2 GLFT, Ours), with
95% bootstrap CIs, a paired bootstrap of Ours−baseline and a Wilcoxon test in
`reports/summary.md`. Markout at longer horizons is less negative than plain GLFT.
`on_tick` latency is sub-millisecond (p50/p99/p999 in the report). Ablations show VPIN and
the pull logic each contribute; removing the worst-case inventory cap breaches Q_max
(shown by a test). Honestly, in volatile-but-non-toxic regimes the overlay gives up upside
a passive wide quoter keeps; the net across regimes is still best. All numbers come from
`make bench`.

## 7. Trade-Off Analysis & Scalability Limits
Python was chosen for iteration speed on an 18-hour budget; the hot path is integer and
measured. The bottleneck at 10× is the per-event Python loop and dict-based book updates.
Remedy: a Rust/C++ core for `book/` and `quoting.py` via PyO3, an array-of-levels book,
multi-symbol sharding and a lock-free queue. A live constraint change is one config edit
plus one re-run.

## 8. AI Assistance Audit Log
I used an AI coding assistant to scaffold and draft modules and tests while I reviewed,
corrected and ran everything. Real caught bug: the risk gate's notional cap was
mis-scaled in micro units, silently throttling every quote to one lot; the first
simulation showed ~4% quote uptime, I traced it to the unit derivation, fixed the constant
and added a regression test. Full log, including a VPIN-saturation fix and a skew that
double-counted drift, is in `docs/AI_AUDIT_LOG.md`.
