# Progress log

Single source of truth for where the work stands. Read this and `git log --oneline -20`
before continuing after any reset, then start from the first unchecked item.

## Phase status

- [x] P0 Bootstrap — repo, pinned deps, Makefile, Dockerfile, deadline guard, CI, skeleton `make run`
- [ ] P1 Core MVP — book + matching + invariants, simulator, AS agent, risk gate, ledger, runner, CLI
- [ ] P2 Adversarial depth — GLFT, online estimation, microprice+OFI, VPIN+markout, pull/skew, adversary zoo, stdio adapter
- [ ] P3 Evidence — scenarios, baselines, ablations, bootstrap CIs, latency, HTML report
- [ ] P4 Hardening & docs — property tests, fuzzing, docker timing, README, SUBMISSION, DEFENSE, AI audit
- [ ] P5 Verify & freeze — independent review, fixes, green run, finalize, handoff

## Next action

Build P1: `core/types.py`, then `book/`, with invariant tests alongside.

## Notes

- `make` installed locally via winget (ezwinports.make 4.4.1). Graders use Linux make.
- Docker available locally; verify cold `make run` time during P4.
