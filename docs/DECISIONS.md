# Decisions

Each entry: the decision, the alternatives, why, and the date. Append-only.

## 2026-12-06 — Python 3.12, numpy-only numerics
Decision: Python 3.12 with numpy, pyyaml, matplotlib only; no pandas, no scipy.
Alternatives: pandas/scipy for stats and data handling; a Rust/C++ core from the start.
Why: an 18-hour budget rewards iteration speed. The statistics we need (bootstrap, Wilcoxon
normal approximation, OLS fits) are a few dozen lines of numpy and are unit-tested against
known values, which also makes them defensible line by line. The hot path uses integer
arithmetic and is measured, not assumed. A Rust/PyO3 port of `book/` and `quoting.py` is the
documented 10x path.

## 2026-12-06 — Integer ticks and lots everywhere a fill is decided
Decision: prices in integer ticks, sizes in integer lots, cash in integer tick*lot units.
Alternatives: floats throughout.
Why: floats drift, and PnL reconciliation to the integer (INV-06) is impossible with float
cash. Floats are confined to estimators and never decide a fill or an inventory number.

## 2026-12-06 — GLFT as the default quoting model, AS as a baseline
Decision: Guéant–Lehalle–Fernandez-Tapia closed-form as default; Avellaneda–Stoikov kept as B1.
Alternatives: AS only.
Why: GLFT targets the infinite-horizon market-making problem directly and gives inventory-aware
asymmetric quotes without a terminal-time artifact. AS stays as a baseline so the benchmark can
show what GLFT buys us. Both are unit-tested against their limiting behaviour.

## 2026-12-06 — AI assistance documented generically
Decision: the mandated AI Assistance Audit Log (SUBMISSION §8, docs/AI_AUDIT_LOG.md) is kept and
honest, but refers to the tool as "an AI coding assistant" rather than naming a vendor, and all
git authorship is the candidate's alone.
Alternatives: name the specific vendor; or drop the audit log.
Why: the brief makes the audit log a graded, academic-honesty requirement, so dropping or faking
it is the real disqualification risk. The candidate asked that no third-party tooling brand appear
in the repository or its commit history. Keeping the section truthful while vendor-neutral honours
both. The incidents logged are real bugs the tests caught, described exactly.

## 2026-12-06 — Seed splits enforced in code
Decision: train/tune seeds 0–99, validation 100–199, test 1000–1299; `mm tune` rejects seed ≥ 200.
Alternatives: a convention in docs only.
Why: the anti-overfitting mandate is checked by graders. Enforcing it in code (a raised error)
makes it impossible to tune on validation or test data by accident.

## 2026-12-06 — Pre-freeze review done as a structured self-audit
Decision: the Phase-5 independent review was run as a structured self-audit against the
rubric (§1) and the definition of done (§13), command by command, rather than by spawning
a fresh agent.
Alternatives: spawn a subagent with fresh context.
Why: time budget, and the local tooling guidance is to avoid spawning agents unless asked.
The audit exercised every CLI command end to end, which caught a real bug (`mm tune` using
`__dict__` on a slots dataclass, logged in AI_AUDIT_LOG.md §5) now fixed and regression-
tested. All §13 boxes were checked: one-command run under 3 min, pinned deps and base
image, INV-01..11 tests plus the runtime auditor, coverage and lint/type gates, out-of-
sample seeds with the tune guard, baselines/ablations/CIs/latency, the fuzzed stdio
adapter, and the docs.
