# Adversarial Market-Making Agent

Problem 3 of the Yubi engineering challenge: a market-making agent that quotes
two-sided, manages inventory and defends against toxic flow, built to trade well
against unseen opposing agents in a tournament.

> Full run instructions, architecture and reproduction steps land here in P4.
> For now see `docs/PROGRESS.md` for status and `docs/ARCHITECTURE.md` for design.

## Quick start (preview)

```
make run        # build the image and run the demo profile end to end (< 3 min)
make run-local  # same pipeline in a local venv, no Docker
make test       # fast test suite with the coverage gate
make bench      # full statistical study -> reports/summary.md + report.html
```
