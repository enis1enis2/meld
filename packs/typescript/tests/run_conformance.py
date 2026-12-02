#!/usr/bin/env python3
"""Replay typescript/tests/conformance.json against the pack worker."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parents[2] / "tools"
sys.path.insert(0, str(TOOLS))

from l2_conformance import run_pack_conformance  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(run_pack_conformance("typescript", HERE / "conformance.json"))
