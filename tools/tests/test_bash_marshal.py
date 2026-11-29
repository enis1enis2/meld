#!/usr/bin/env python3
"""Shell-native value codec seam for the promoted bash pack."""
from __future__ import annotations

import json
import pathlib
import subprocess
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]


class BashMarshalTests(unittest.TestCase):
    def test_decode_encode_roundtrip(self):
        script = (
            "source packs/bash/marshal.sh; "
            "meld_decode '{\"$some\":\"5\"}' v; meld_encode v"
        )
        result = subprocess.run(
            ["bash", "-c", script],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertEqual(json.loads(result.stdout.strip()), {"$some": "5"})

    def test_scalar_string_roundtrip(self):
        script = "source packs/bash/marshal.sh; meld_decode hello v; meld_encode v"
        result = subprocess.run(
            ["bash", "-c", script],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertEqual(json.loads(result.stdout.strip()), "hello")


if __name__ == "__main__":
    unittest.main()
