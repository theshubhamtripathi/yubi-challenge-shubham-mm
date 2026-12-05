# Progress log

Single source of truth for where the work stands. Read this and `git log --oneline -20`
before continuing after any reset, then start from the first unchecked item.

## Phase status

- [x] P0 Bootstrap — repo, pinned deps, Makefile, Dockerfile, deadline guard, CI, skeleton `make run`
- [x] P1 Core MVP — book + matching + invariants, simulator, AS agent, risk gate, ledger, runner, CLI
- [x] P2 Adversarial depth — GLFT, online estimation, microprice+OFI, VPIN+markout, pull/skew, adversary zoo, stdio adapter
- [x] P3 Evidence — scenarios, baselines, ablations, bootstrap CIs, latency, HTML report
- [x] P4 Hardening & docs — property tests, fuzzing, docker cold-run timing, all docs, AI audit
- [x] P5 Verify & freeze — self-audit against the rubric, fixes applied, green run, freeze

## Definition of done

- [x] `make run` builds and runs end to end in < 3 min (cold 110 s, warm 8 s, in README)
- [x] All dependencies and the base image pinned (digest); clean rebuild succeeds
- [x] INV-01..INV-11 each have a passing dedicated test; RuntimeAuditor runs in `make run`
- [x] Coverage 91% overall, >90% on book/risk/accounting; ruff and mypy clean
- [x] Out-of-sample test seeds (>=1000); tuning restricted to seeds < 200 in code
- [x] Baselines, ablations, bootstrap CIs and latency in reports/summary.md
- [x] play-stdio works and is fuzz-tested; tournament instructions in README
- [x] SUBMISSION.md exact template, 776 words, real AI-audit incident
- [x] DEFENSE.md has pitch, code tour, 30 Q&A, live-change drills, honest weaknesses
- [x] Independent review (self-audit) done; the bug it found is fixed and tested
- [ ] Finalized: remote HEAD == Y, repo public, handoff written (done in the freeze step)

## Notes

- `make` installed locally via winget (ezwinports.make 4.4.1). Graders use Linux make.
- Docker verified: cold `make run` 110 s, warm 8 s (Docker Desktop on WSL2). Under the
  180 s limit and the 150 s soft target. Image builds and runs the demo end to end.
- Full bench: `mm bench --profile full` runs in ~5 min (20 test seeds x 11 regimes x 8
  strategies); summary and report committed under reports/.
