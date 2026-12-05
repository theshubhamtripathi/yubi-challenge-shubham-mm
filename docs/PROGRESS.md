# Progress log

Single source of truth for where the work stands. Read this and `git log --oneline -20`
before continuing after any reset, then start from the first unchecked item.

## Phase status

- [x] P0 Bootstrap — repo, pinned deps, Makefile, Dockerfile, deadline guard, CI, skeleton `make run`
- [x] P1 Core MVP — book + matching + invariants, simulator, AS agent, risk gate, ledger, runner, CLI
- [x] P2 Adversarial depth — GLFT, online estimation, microprice+OFI, VPIN+markout, pull/skew, adversary zoo, stdio adapter
- [x] P3 Evidence — scenarios, baselines, ablations, bootstrap CIs, latency, HTML report
- [ ] P4 Hardening & docs — property tests + fuzzing done; README/ARCHITECTURE/DEFENSE/AI audit done; SUBMISSION + docker timing pending
- [ ] P5 Verify & freeze — independent review, fixes, green run, finalize, handoff

## Next action

Finish SUBMISSION.md from the full bench numbers, verify Docker cold `make run` time,
independent review pass, then finalize (freeze commit X, hash commit Y, tag, push).

## Notes

- `make` installed locally via winget (ezwinports.make 4.4.1). Graders use Linux make.
- Docker verified: cold `make run` 110 s, warm 8 s (Docker Desktop on WSL2). Under the
  180 s limit and the 150 s soft target. Image builds and runs the demo end to end.
- Full bench: `mm bench --profile full` runs in ~5 min (20 test seeds x 11 regimes x 8
  strategies); summary and report committed under reports/.
