#!/usr/bin/env python3
"""Tests for the L2 spike T2 harness (Task 2)."""
from __future__ import annotations

import base64
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

TOOLS = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))

import t2_spike  # noqa: E402


class T2SpikeTests(unittest.TestCase):
    def test_workers_mapping_covers_bash_and_c(self):
        self.assertEqual(t2_spike.WORKERS["bash"][0], "sh")
        self.assertTrue(t2_spike.WORKERS["bash"][1].endswith("packs/bash/worker.sh"))
        self.assertTrue(t2_spike.WORKERS["c"][1].endswith("packs/c/run_worker.sh"))
        self.assertTrue(t2_spike.WORKERS["cpp"][1].endswith("packs/cpp/run_worker.sh"))

    def test_typescript_family_packs_are_declared_l2(self):
        for lang in ("typescript", "tsx"):
            self.assertEqual(t2_spike.declared_level(lang), "L2")
            self.assertTrue(t2_spike.WORKERS[lang][1].endswith(
                f"packs/{lang}/run_worker.sh"))

    def test_data_packs_are_declared_l2(self):
        for lang in ("json", "toml", "yaml"):
            self.assertEqual(t2_spike.declared_level(lang), "L2")
            self.assertEqual(t2_spike.RUNTIME_COMMANDS[lang], "py3l2")
            self.assertIn(lang, t2_spike.STDOUT_EXPECT)

    def test_doc_packs_are_declared_l2(self):
        for lang in ("css", "html", "markdown"):
            self.assertEqual(t2_spike.declared_level(lang), "L2")
            self.assertIn(lang, t2_spike.STDOUT_EXPECT)
            self.assertIn(lang, t2_spike.ERROR_CODE)

    def test_sql_and_solidity_packs_are_declared_l2(self):
        for lang in ("sql", "solidity"):
            self.assertEqual(t2_spike.declared_level(lang), "L2")
            self.assertIn(lang, t2_spike.STDOUT_EXPECT)

    def test_typescript_launchers_use_node16_resolution(self):
        for lang in ("typescript", "tsx"):
            text = (t2_spike.ROOT / "packs" / lang / "run_worker.sh").read_text(
                encoding="utf-8"
            )
            self.assertIn("--module node16", text)
            self.assertIn("--moduleResolution node16", text)
            self.assertNotIn("--moduleResolution node ", text)

    def test_jvm_and_csharp_packs_are_declared_l2(self):
        for lang in ("java", "scala", "csharp"):
            self.assertEqual(t2_spike.declared_level(lang), "L2")
            self.assertIn(lang, t2_spike.RUNTIME_COMMANDS)
            self.assertIn(lang, t2_spike.PRINT_CODE)
            self.assertIn(lang, t2_spike.ERROR_CODE)

    def test_native_compiler_packs_are_declared_l2(self):
        for lang in ("rust", "go", "zig"):
            self.assertEqual(t2_spike.declared_level(lang), "L2")
            self.assertIn(lang, t2_spike.RUNTIME_COMMANDS)
            self.assertTrue(t2_spike.WORKERS[lang][1].endswith(
                f"packs/{lang}/run_worker.sh"))

    def test_scripting_and_functional_packs_are_declared_l2(self):
        for lang in ("ruby", "php", "r", "haskell", "ocaml", "dart"):
            self.assertEqual(t2_spike.declared_level(lang), "L2")
            self.assertIn(lang, t2_spike.RUNTIME_COMMANDS)
            self.assertIn(lang, t2_spike.PRINT_CODE)
            self.assertIn(lang, t2_spike.ERROR_CODE)

    def test_compiler_runtime_falls_back_to_cc_when_gcc_is_absent(self):
        self.assertIn(t2_spike.RUNTIME_COMMANDS["c"], {"gcc", "cc"})
        self.assertIn(t2_spike.RUNTIME_COMMANDS["cpp"], {"g++", "c++"})
        with mock.patch.object(t2_spike.shutil, "which", lambda cmd: None if cmd == "gcc" else "/bin/true"):
            self.assertEqual(t2_spike._first_runtime("gcc", "cc"), "cc")

    def test_vectors_has_15_canonical_values(self):
        self.assertEqual(len(t2_spike.VECTORS), 15)
        self.assertEqual(t2_spike.VECTORS["bigint"], "123456789012345678901234567890")
        self.assertEqual(
            t2_spike.VECTORS["bytes"],
            {"$bytes": base64.b64encode(bytes([0, 1, 0xFE])).decode("ascii")},
        )

    def test_spec_vectors_use_tagged_ints(self):
        self.assertEqual(len(t2_spike.SPEC_VECTORS), 15)
        self.assertEqual(t2_spike.SPEC_VECTORS["int"], {"$int": "42"})
        self.assertEqual(
            t2_spike.SPEC_VECTORS["list"], [{"$int": "1"}, {"$int": "2"}, {"$int": "3"}]
        )

    def test_reference_vector_sets_match_shipped_pack_emission(self):
        self.assertIs(t2_spike.REFERENCE_VECTORS["python"], t2_spike.SPEC_VECTORS)
        self.assertIs(t2_spike.REFERENCE_VECTORS["javascript"], t2_spike.VECTORS)
        self.assertIs(t2_spike.REFERENCE_VECTORS["lua"], t2_spike.VECTORS)

    def test_every_worker_has_runtime_and_behaviour_entries(self):
        for lang in t2_spike.WORKERS:
            self.assertIn(lang, t2_spike.RUNTIME_COMMANDS, lang)
            self.assertIn(lang, t2_spike.PRINT_CODE, lang)
            self.assertIn(lang, t2_spike.ERROR_CODE, lang)

    def test_available_langs_requires_declared_l2(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            for lang in t2_spike.WORKERS:
                pack = root / "packs" / lang
                pack.mkdir(parents=True)
                level = "L1" if lang == "lua" else "L2"
                (pack / "pack.toml").write_text(
                    f'level = "{level}"\n', encoding="utf-8"
                )
            with mock.patch.object(t2_spike, "ROOT", root), mock.patch.object(
                t2_spike.shutil, "which", lambda cmd: "/bin/true"
            ):
                langs = t2_spike.available_langs()
        self.assertNotIn("lua", langs)
        self.assertIn("c", langs)

    def test_available_langs_skips_missing_runtime(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            for lang in t2_spike.WORKERS:
                pack = root / "packs" / lang
                pack.mkdir(parents=True)
                (pack / "pack.toml").write_text('level = "L2"\n', encoding="utf-8")
            which = lambda cmd: None if cmd == "lua" else "/bin/true"
            with mock.patch.object(t2_spike, "ROOT", root), mock.patch.object(
                t2_spike.shutil, "which", which
            ):
                langs = t2_spike.available_langs()
        self.assertNotIn("lua", langs)
        self.assertIn("bash", langs)
        self.assertIn("c", langs)

    def test_worker_call_times_out_instead_of_hanging(self):
        silent = [sys.executable, "-c", "import time; time.sleep(30)"]
        with mock.patch.object(t2_spike, "WORKERS", {"silent": silent}), mock.patch.object(
            t2_spike, "READ_TIMEOUT", 0.5
        ):
            worker = t2_spike.Worker("silent")
            try:
                with self.assertRaises(t2_spike.WorkerError) as caught:
                    worker.call("initialize", {})
                self.assertEqual(caught.exception.code, "WorkerTimeout")
            finally:
                worker.close()


if __name__ == "__main__":
    unittest.main()
