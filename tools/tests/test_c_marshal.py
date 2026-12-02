#!/usr/bin/env python3
"""Compile and run the checked-in C value-codec vector test."""
from __future__ import annotations

import pathlib
import shutil
import subprocess
import tempfile
import unittest

TOOLS = pathlib.Path(__file__).resolve().parents[1]
ROOT = TOOLS.parent
PACK = ROOT / "packs" / "c"


@unittest.skipUnless(shutil.which("cc"), "cc is not on PATH")
class CMarshalTests(unittest.TestCase):
    def test_marshal_roundtrips_all_vectors(self):
        # /mnt/data is bind-mounted into the chroot used by the cc wrapper on
        # the Linux test host, so the compiler and this process see the output.
        tmp_parent = "/mnt/data" if pathlib.Path("/mnt/data").is_dir() else None
        with tempfile.TemporaryDirectory(prefix="meld-c-marshal-", dir=tmp_parent) as tmp:
            binary = pathlib.Path(tmp) / "test_marshal"
            compile_proc = subprocess.run(
                [
                    "cc", "-std=c11", "-O2",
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
