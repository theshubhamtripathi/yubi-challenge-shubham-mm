"""Validate SUBMISSION.md: required headings present and word count within budget.

Exit non-zero on any failure so `make check` and CI catch a malformed submission.
The word count ignores the metadata header block and counts the body only.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

WORD_LIMIT = 800
TARGET = 780

REQUIRED_HEADINGS = [
    "## 1. Problem Definition",
    "## 2. Solution Approach with usecase",
    "## 3. User Interface Design",
    "## 4. System Architecture & Technical Approach",
    "## 5. Invariants, Concurrency & Edge Conditions",
    "## 6. Empirical Benchmarks & Performance Metrics",
    "## 7. Trade-Off Analysis & Scalability Limits",
    "## 8. AI Assistance Audit Log",
]


def count_words(text: str) -> int:
    # Count the body after the first H2 heading; the header block is metadata.
    first = text.find("## 1.")
    body = text[first:] if first != -1 else text
    return len(re.findall(r"\S+", body))


def main() -> int:
    path = Path(__file__).resolve().parent.parent / "SUBMISSION.md"
    if not path.exists():
        print(f"FAIL: {path} does not exist")
        return 1
    text = path.read_text(encoding="utf-8")

    problems: list[str] = []
    for heading in REQUIRED_HEADINGS:
        if heading not in text:
            problems.append(f"missing heading: {heading!r}")

    words = count_words(text)
    if words > WORD_LIMIT:
        problems.append(f"body is {words} words, over the {WORD_LIMIT} limit")

    if problems:
        for p in problems:
            print(f"FAIL: {p}")
        return 1

    flag = "" if words <= TARGET else f" (over soft target {TARGET})"
    print(f"OK: all headings present, body {words} words{flag}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
