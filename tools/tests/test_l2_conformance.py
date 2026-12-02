#!/usr/bin/env python3
"""Tests for the shared L2 pack conformance runner."""
from __future__ import annotations

import json
import pathlib
import shutil
import sys
import tempfile
import unittest
from unittest import mock

TOOLS = pathlib.Path(__file__).resolve().parents[1]
ROOT = TOOLS.parent
sys.path.insert(0, str(TOOLS))

import l2_conformance  # noqa: E402
import t2_spike  # noqa: E402


def _wire_cases() -> list[dict]:
    return [{"name": f"wire-{i}", "wire": i} for i in range(15)]


class FakeWorker:
    def __init__(self, lang: str):
        self.lang = lang
        self.calls: list[tuple[str, dict]] = []
        self.values: dict[str, object] = {}

    def call(self, method: str, params: dict) -> dict:
        self.calls.append((method, params))
        if method == "initialize":
            return {"protocol": "meld-t2/1", "level": "L2"}
        if method == "call":
            return {"value": {"$int": "7"}}
        if method == "drop":
            return {"ok": True}
        if method == "import":
            self.values[params["name"]] = params["value"]
            return {"ok": True}
        if method == "fetch":
            return {"value": self.values[params["name"]]}
        return {"ok": True}

    def close(self) -> None:
        return None


class L2ConformanceTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("sh"), "POSIX sh required for C worker")
    def test_c_pack_conformance_passes(self):
        path = ROOT / "packs" / "c" / "tests" / "conformance.json"
        self.assertEqual(l2_conformance.run_pack_conformance("c", path), 0)

    def test_sql_conformance_has_region_state_cases(self):
        path = ROOT / "packs" / "sql" / "tests" / "conformance.json"
        cases = json.loads(path.read_text(encoding="utf-8"))["cases"]
        state_cases = [case for case in cases if case.get("region_id") == "state-test"]
        self.assertEqual(len(state_cases), 2)
        self.assertIn("CREATE TABLE", state_cases[0]["code"])
        self.assertIn("SELECT", state_cases[1]["code"])

    def test_call_case_uses_runner_value_unwrap(self):
        cases = {
            "protocol": "meld-t2/1",
            "level": "L2",
            "cases": _wire_cases()
            + [
                {
                    "name": "call-drop",
                    "call": {"fn": {"$fn": "produce"}, "args": []},
                    "expect": {"value": {"$int": "7"}},
                },
                {"name": "drop", "drop": {"handle_id": "h1"}, "expect": {"ok": True}},
            ],
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "conformance.json"
            path.write_text(json.dumps(cases), encoding="utf-8")
            with mock.patch.object(l2_conformance, "Worker", FakeWorker):
                self.assertEqual(l2_conformance.run_pack_conformance("fake", path), 0)


if __name__ == "__main__":
    unittest.main()
