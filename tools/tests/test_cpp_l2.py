#!/usr/bin/env python3
"""L2 protocol seam for the stretch C++ pack."""
from __future__ import annotations

import pathlib
import sys
import unittest

TOOLS = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))

from t2_spike import SPEC_VECTORS, VECTORS, Worker, WorkerError  # noqa: E402


class CppL2Tests(unittest.TestCase):
    def test_handshake_is_l2(self):
        worker = Worker("cpp")
        try:
            result = worker.call(
                "initialize", {"protocol": "meld-t2/1", "lang": "cpp"}
            )
        finally:
            worker.close()
        self.assertEqual(result["level"], "L2")
        self.assertIn("values", result["caps"])
        self.assertIn("eval", result["caps"])

    def test_all_15_vectors_roundtrip(self):
        worker = Worker("cpp")
        try:
            worker.call("initialize", {"protocol": "meld-t2/1", "lang": "cpp"})
            for label, vectors in (("legacy", VECTORS), ("spec", SPEC_VECTORS)):
                for name, wire in vectors.items():
                    binding = f"v_{label}_{name}"
                    worker.call("import", {"name": binding, "value": wire})
                    self.assertEqual(
                        worker.call("fetch", {"name": binding})["value"],
                        wire,
                        f"{label}:{name}",
                    )
        finally:
            worker.close()

    def test_execute_stdout_and_error(self):
        worker = Worker("cpp")
        try:
            worker.call("initialize", {"protocol": "meld-t2/1", "lang": "cpp"})
            result = worker.call(
                "execute",
                {"region_id": "r0", "code": 'MELD_PRINT("hi");', "env": {}},
            )
            self.assertEqual(result["stdout"], ["hi"])
            with self.assertRaises(WorkerError) as caught:
                worker.call(
                    "execute",
                    {"region_id": "r1", "code": 'meld_error("boom");', "env": {}},
                )
            self.assertIn("boom", caught.exception.message)
        finally:
            worker.close()

    def test_eval_returns_canonical_int(self):
        worker = Worker("cpp")
        try:
            worker.call("initialize", {"protocol": "meld-t2/1", "lang": "cpp"})
            self.assertEqual(
                worker.call("eval", {"region_id": "e0", "code": "20"})["value"],
                {"$int": "20"},
            )
        finally:
            worker.close()


if __name__ == "__main__":
    unittest.main()
