"""Report time remaining to the submission freeze and cutoff, in IST.

Pure standard library so it behaves the same on Linux, macOS and Windows (BSD
`date` has no `-d`). The pre-commit hook calls this with --guard to block any
commit after the freeze margin.
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")

# From the brief: hard cutoff Sunday 2026-12-06 17:00 IST, feature freeze 16:30.
CUTOFF = datetime(2026, 12, 6, 17, 0, tzinfo=IST)
FREEZE = datetime(2026, 12, 6, 16, 30, tzinfo=IST)
# The guard trips 5 minutes before freeze end to leave margin for clock skew.
GUARD = datetime(2026, 12, 6, 16, 55, tzinfo=IST)


def _fmt(delta_seconds: float) -> str:
    sign = "-" if delta_seconds < 0 else ""
    s = abs(int(delta_seconds))
    h, rem = divmod(s, 3600)
    m, _ = divmod(rem, 60)
    return f"{sign}{h}h{m:02d}m"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="IST deadline status for the submission.")
    parser.add_argument(
        "--guard",
        action="store_true",
        help="Exit non-zero once past the 16:55 IST commit-guard margin.",
    )
    args = parser.parse_args(argv)

    now = datetime.now(IST)

    if args.guard:
        if now >= GUARD:
            sys.stderr.write(
                f"deadline guard: it is {now:%Y-%m-%d %H:%M %Z}, past the "
                f"{GUARD:%H:%M} IST commit guard. Refusing the commit.\n"
            )
            return 1
        return 0

    print(f"now (IST):      {now:%Y-%m-%d %H:%M:%S %Z}")
    print(f"freeze (16:30): {_fmt((FREEZE - now).total_seconds())} remaining")
    print(f"cutoff (17:00): {_fmt((CUTOFF - now).total_seconds())} remaining")
    if now >= CUTOFF:
        print("STATUS: past cutoff - do not push to the submitted branch.")
    elif now >= FREEZE:
        print("STATUS: in freeze window - no feature work, finalize only.")
    else:
        print("STATUS: open - keep working.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
