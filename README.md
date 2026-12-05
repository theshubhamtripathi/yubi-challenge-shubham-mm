# Adversarial Market-Making Agent

Problem 3 of the Yubi engineering challenge. A market-making agent that quotes two
sides, manages inventory, and defends against toxic flow (informed traders, snipers,
spoofers, pingers and a competing maker), built to trade against unseen opposing agents
in a tournament as well as against the bundled simulator.

## One command

```
make run
```

This builds the Docker image and runs the demo profile end to end on sample data: it
runs four strategies (a fixed-spread baseline, Avellaneda-Stoikov, GLFT, and the full
agent) across four regimes on test seeds, checks every invariant with the runtime
auditor, prints a results table, and writes `reports/summary.md` and
`reports/report.html`. It is sized to finish well under the 3-minute limit.

Measured `make run` on the author's machine (Docker on WSL2): **cold 110 s** (first build,
no layer cache) and **warm 8 s** (image cached). Both are under the 180 s hard limit; the
cold time is dominated by the one-time dependency layer build.

## Run against your own data

```
make run-local                                   # same pipeline in a local venv, no Docker
mm run --profile full                            # the full study (all 11 regimes, more seeds)
mm bench --profile full                          # full study + baselines + ablations -> reports/
```

Change any constraint in `configs/agent.yaml` (risk limits, gamma, toxicity knobs) and
re-run; the panel's live changes are one-line edits here. Scenario parameter *ranges*
live in `configs/scenarios/*.yaml` — episodes are sampled from ranges, never fixed paths.

## Plug into a tournament harness

The agent speaks one JSON object per line on stdin and replies with one per line on
stdout:

```
mm play-stdio --config configs/agent.yaml < data/sample/book_stream.jsonl
```

Input snapshot: `{"ts", "bids":[[price,lots]...], "asks":[...], "trades":[[price,lots,aggressor]...],
"inventory", "cash", "working":[[id,side,price,lots]...]}`. Output decision:
`{"cancels":[id...], "orders":[[side,price,lots,tif]...]}` with `side` 1=bid/-1=ask and
`tif` one of `post_only|ioc|gtc`. Malformed input yields a safe cancel-all line and a
note on stderr, never a crash. If the tournament ships a different protocol, implement an
adapter next to `adapters/jsonl_stdio.py` against the `Agent` protocol in
`adapters/base.py` (`on_tick(view) -> Decision`); the strategy code does not change.

## Execution flow

```
market data -> fair value -> sigma/A/k -> toxicity -> base quotes (GLFT/AS)
            -> adversarial overlay -> OMS diff -> risk gate -> exchange
            -> fills -> ledger -> runtime auditor
```

See `docs/ARCHITECTURE.md` for the module map and the design rationale.

## Commands

```
make test       # fast test suite with the coverage gate (>=85% on book/risk/accounting)
make lint       # ruff
make typecheck  # mypy (strict on book/risk/accounting)
make check      # lint + typecheck + tests + submission check
make bench      # full statistical study -> reports/summary.md + report.html
make clean      # remove caches and generated reports
```

## Reproducing every number

Every reported number comes from a script, never typed by hand.

- `make bench` writes `reports/summary.md` (aggregate PnL with 95% bootstrap CIs, paired
  bootstrap and Wilcoxon vs each baseline, per-scenario PnL, markout curves, latency
  percentiles, environment) and the self-contained `reports/report.html`.
- Seed discipline is enforced in code: `mm tune` refuses any seed >= 200; reporting uses
  only test seeds >= 1000. Train/tune 0-99, validation 100-199, test 1000-1299.
- A fixed `(seed, scenario, config)` is byte-for-byte reproducible (tested, INV-10).

## Known limitations

- In strongly trending, non-toxic markets the defensive overlay gives up some upside that
  a passive wide-spread quoter keeps; the agent trades this for large protection in toxic
  regimes. The ablation table quantifies it.
- The book and matching loop are pure Python; the 10x path is a Rust/PyO3 core for
  `book/` and `quoting.py` (see `docs/DEFENSE.md`).
- Single instrument. Multi-asset is sketched as future work in `docs/DEFENSE.md`.
