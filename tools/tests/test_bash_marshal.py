#!/usr/bin/env python3
"""Shell-native value codec seam for the promoted bash pack."""
from __future__ import annotations

import json
import os
import pathlib
import shutil
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]


def run_bash(script: str) -> subprocess.CompletedProcess[str]:
    # On Windows, CreateProcess searches System32 before PATH, so a bare
    # "bash" can resolve to the WSL launcher instead of Git Bash. Resolve it
    # explicitly. Also pin the codec's `python3` helper to this interpreter
    # and keep stderr for actionable failures.
    bash = shutil.which("bash") or "bash"
    env = os.environ.copy()
    env["MELD_TEST_PYTHON"] = sys.executable
    wrapped = 'python3() { "$MELD_TEST_PYTHON" "$@"; }\n' + script
    result = subprocess.run(
        [bash, "-c", wrapped],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        raise AssertionError(
            f"bash exited {result.returncode}\n"
            f"stdout:\n{result.stdout}\n"
            f"stderr:\n{result.stderr}"
        )
    return result


class BashMarshalTests(unittest.TestCase):
    def test_decode_encode_roundtrip(self):
        script = (
            "source packs/bash/marshal.sh; "
            "meld_decode '{\"$some\":\"5\"}' v; meld_encode v"
        )
        result = run_bash(script)
        self.assertEqual(json.loads(result.stdout.strip()), {"$some": "5"})

    def test_scalar_string_roundtrip(self):
        script = "source packs/bash/marshal.sh; meld_decode hello v; meld_encode v"
        result = run_bash(script)
        self.assertEqual(json.loads(result.stdout.strip()), "hello")


if __name__ == "__main__":
    unittest.main()
