#!/usr/bin/env python3
"""Compile and run the C++ pack's value-codec vector test as C++17."""
from __future__ import annotations

import pathlib
import shutil
import subprocess
import tempfile
import unittest

TOOLS = pathlib.Path(__file__).resolve().parents[1]
ROOT = TOOLS.parent
PACK = ROOT / "packs" / "cpp"
COMPILER = next((name for name in ("c++", "g++") if shutil.which(name)), None)


@unittest.skipUnless(COMPILER, "c++/g++ is not on PATH")
class CppMarshalTests(unittest.TestCase):
    def test_marshal_roundtrips_all_vectors(self):
        tmp_parent = "/mnt/data" if pathlib.Path("/mnt/data").is_dir() else None
        with tempfile.TemporaryDirectory(prefix="meld-cpp-marshal-", dir=tmp_parent) as tmp:
            binary = pathlib.Path(tmp) / "test_marshal"
            compile_proc = subprocess.run(
                [
                    COMPILER, "-std=c++17", "-O2",
                    "-I", PACK.as_posix(),
                    (PACK / "marshal.c").as_posix(),
                    (PACK / "tests/test_marshal.c").as_posix(),
                    "-o", binary.as_posix(),
                ],
                cwd=tmp,
                capture_output=True,
                text=True,
            )
            self.assertEqual(compile_proc.returncode, 0, compile_proc.stderr)
            run = subprocess.run(
                [binary.as_posix()], cwd=tmp, capture_output=True, text=True
            )
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            self.assertIn("vectors ok", run.stdout)


if __name__ == "__main__":
    unittest.main()
