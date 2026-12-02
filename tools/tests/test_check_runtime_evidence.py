from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))

from check_runtime_evidence import REQUIRED_RUNTIMES, check_runtime_evidence  # noqa: E402


def evidence_text(linux_free: float) -> str:
    lines = []
    for runtime in REQUIRED_RUNTIMES:
        lines.extend(
            [
                f"## {runtime}",
                "- host: linux",
                f"- version: {runtime}-1.0",
                "- free_before_gb: 5.0",
                f"- free_after_gb: {linux_free}",
                "",
            ]
        )
    return "\n".join(lines)


class RuntimeEvidenceTests(unittest.TestCase):
    def test_accepts_complete_evidence_above_guards(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "runtime-installs.md"
            path.write_text(evidence_text(1.1), encoding="utf-8")
            self.assertEqual(check_runtime_evidence(path), 0)

    def test_rejects_linux_below_storage_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "runtime-installs.md"
            path.write_text(evidence_text(0.9), encoding="utf-8")
            self.assertEqual(check_runtime_evidence(path), 1)


if __name__ == "__main__":
    unittest.main()
