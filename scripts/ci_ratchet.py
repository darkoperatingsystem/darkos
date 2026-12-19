#!/usr/bin/env python3
"""Lint/type ratchet for local CI (A+ roadmap M74).

Counts ruff violations per rule code and mypy errors per error code, and
compares them with ``ci/ratchet-baseline.json``. Fails if any count rises or a
new code appears. Counts that fall are reported so the baseline can be
tightened with ``--update`` (which never loosens an existing entry).

Usage:
    scripts/ci_ratchet.py            # check
    scripts/ci_ratchet.py --update   # tighten baseline to current counts
    scripts/ci_ratchet.py --init     # write baseline from scratch (first run only)
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Dict, List, Tuple

ROOT = Path(__file__).resolve().parent.parent
BASELINE = ROOT / "ci" / "ratchet-baseline.json"
MYPY_CODE = re.compile(r": error: .*\[([a-z0-9-]+)\]\s*$")

Counts = Dict[str, Dict[str, int]]


def ruff_counts() -> Dict[str, int]:
    proc = subprocess.run(
        ["ruff", "check", "src", "test", "--output-format", "json", "--exit-zero"],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )
    if proc.returncode != 0:
        raise SystemExit(f"ruff failed to run:\n{proc.stderr}")
    return dict(Counter(item["code"] or "syntax" for item in json.loads(proc.stdout or "[]")))


def mypy_counts() -> Dict[str, int]:
    proc = subprocess.run(
        ["mypy", "src/darkos"], cwd=ROOT, capture_output=True, text=True, check=False,
    )
    if proc.returncode not in (0, 1):
        raise SystemExit(f"mypy crashed (exit {proc.returncode}):\n{proc.stderr}{proc.stdout[-2000:]}")
    counts: Counter = Counter()
    for line in proc.stdout.splitlines():
        m = MYPY_CODE.search(line)
        if m:
            counts[m.group(1)] += 1
        elif ": error:" in line:
            counts["uncoded"] += 1
    return dict(counts)


def compare(baseline: Counts, current: Counts) -> Tuple[List[str], List[str]]:
    """Returns (regressions, improvements) as human-readable lines."""
    regressions: List[str] = []
    improvements: List[str] = []
    for tool in sorted(set(baseline) | set(current)):
        base = baseline.get(tool, {})
        cur = current.get(tool, {})
        for code in sorted(set(base) | set(cur)):
            b, c = base.get(code, 0), cur.get(code, 0)
            if c > b:
                regressions.append(f"{tool} {code}: {b} -> {c} (+{c - b})")
            elif c < b:
                improvements.append(f"{tool} {code}: {b} -> {c}")
    return regressions, improvements


def tighten(baseline: Counts, current: Counts) -> Counts:
    """Lowers baseline entries to current counts; never raises one, drops zeros."""
    out: Counts = {}
    for tool, base in baseline.items():
        cur = current.get(tool, {})
        tight = {code: min(n, cur.get(code, 0)) for code, n in base.items()}
        out[tool] = {code: n for code, n in sorted(tight.items()) if n > 0}
    return out


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    group = ap.add_mutually_exclusive_group()
    group.add_argument("--update", action="store_true", help="tighten baseline to current counts")
    group.add_argument("--init", action="store_true", help="write baseline from current counts")
    args = ap.parse_args(argv)

    current: Counts = {"ruff": ruff_counts(), "mypy": mypy_counts()}
    totals = {tool: sum(c.values()) for tool, c in current.items()}

    if args.init:
        if BASELINE.exists():
            print(f"{BASELINE} exists; use --update to tighten it", file=sys.stderr)
            return 2
        BASELINE.parent.mkdir(parents=True, exist_ok=True)
        BASELINE.write_text(json.dumps({t: dict(sorted(c.items())) for t, c in current.items()},
                                       indent=2) + "\n")
        print(f"baseline written: {totals}")
        return 0

    if not BASELINE.is_file():
        print(f"missing {BASELINE}; run with --init once", file=sys.stderr)
        return 2
    baseline: Counts = json.loads(BASELINE.read_text())
    regressions, improvements = compare(baseline, current)

    if args.update:
        BASELINE.write_text(json.dumps(tighten(baseline, current), indent=2) + "\n")
        print(f"baseline tightened ({len(improvements)} codes improved); totals now {totals}")
        return 1 if regressions else 0

    for line in improvements:
        print(f"improved: {line}")
    if improvements:
        print("run scripts/ci_ratchet.py --update to lock in the improvements")
    if regressions:
        print("RATCHET FAILED — new lint/type problems:", file=sys.stderr)
        for line in regressions:
            print(f"  {line}", file=sys.stderr)
        return 1
    print(f"ratchet ok: {totals}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
