#!/usr/bin/env python3
"""L2 protocol seam for the promoted bash pack."""
from __future__ import annotations

import pathlib
import sys
import unittest

TOOLS = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))

from t2_spike import SPEC_VECTORS, VECTORS, Worker  # noqa: E402


class BashL2Tests(unittest.TestCase):
    def test_handshake_is_l2(self):
        worker = Worker("bash")
        try:
            result = worker.call(
                "initialize", {"protocol": "meld-t2/1", "lang": "bash"}
            )
        finally:
            worker.close()
        self.assertEqual(result["level"], "L2")
        self.assertIn("values", result["caps"])
        self.assertIn("eval", result["caps"])

    def test_all_15_vectors_roundtrip_via_import_fetch(self):
        worker = Worker("bash")
        try:
            worker.call("initialize", {"protocol": "meld-t2/1", "lang": "bash"})
            for name, wire in VECTORS.items():
                binding = f"v_{name}"
                worker.call("import", {"name": binding, "value": wire})
                self.assertEqual(
                    worker.call("fetch", {"name": binding})["value"], wire, name
                )
        finally:
            worker.close()

    def test_all_15_spec_vectors_roundtrip_via_import_fetch(self):
        worker = Worker("bash")
        try:
            worker.call("initialize", {"protocol": "meld-t2/1", "lang": "bash"})
            for name, wire in SPEC_VECTORS.items():
                binding = f"v_spec_{name}"
                worker.call("import", {"name": binding, "value": wire})
                self.assertEqual(
                    worker.call("fetch", {"name": binding})["value"], wire, name
                )
        finally:
            worker.close()

    def test_eval_returns_a_meld_value(self):
        worker = Worker("bash")
        try:
            worker.call("initialize", {"protocol": "meld-t2/1", "lang": "bash"})
            self.assertEqual(
                worker.call("eval", {"region_id": "e0", "code": "20 + 22"})["value"],
                "42",
            )
        finally:
            worker.close()


if __name__ == "__main__":
    unittest.main()
