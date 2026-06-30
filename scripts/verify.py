#!/usr/bin/env python3
"""Repeatable local verification for the WeChat Time-Series Paper Collector.

Runs two checks and exits non-zero if either fails:

1. The full pytest suite.
2. An end-to-end CLI smoke ingest over the bundled fixture articles, asserting
   the expected index files are produced.

Usage:
    python scripts/verify.py
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures" / "articles"
EXPECTED_INDEXES = ("articles.jsonl", "papers.csv", "papers.jsonl", "papers.md")


def run_tests() -> bool:
    print("[verify] running pytest ...")
    return subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=ROOT).returncode == 0


def smoke_ingest() -> bool:
    print("[verify] running CLI smoke ingest over fixtures ...")
    if not FIXTURES.is_dir():
        print(f"[verify] FAIL: fixtures directory missing: {FIXTURES}")
        return False
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        completed = subprocess.run(
            [sys.executable, "-m", "paper_collector", "ingest", "--input", str(FIXTURES), "--root", str(root)],
            cwd=ROOT,
        )
        if completed.returncode != 0:
            print("[verify] FAIL: ingest command exited non-zero")
            return False
        missing = [name for name in EXPECTED_INDEXES if not (root / "indexes" / name).exists()]
        if missing:
            print(f"[verify] FAIL: missing expected index files: {missing}")
            return False
        if not list((root / "library").glob("**/metadata.json")):
            print("[verify] FAIL: no paper metadata written from fixtures")
            return False
    print("[verify] smoke ingest OK")
    return True


def main() -> int:
    if not run_tests():
        print("[verify] FAIL: pytest reported failures")
        return 1
    if not smoke_ingest():
        return 1
    print("[verify] ALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
