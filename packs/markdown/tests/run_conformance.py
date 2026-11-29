#!/usr/bin/env python3
"""Replay markdown/tests/conformance.json against the pack worker."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "tools"))

from l2_conformance import run_pack_conformance  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(run_pack_conformance("markdown", HERE / "conformance.json"))
