#!/usr/bin/env python3
"""Focused regression tests for PR #16 review findings."""
from __future__ import annotations

import pathlib
import shutil
import sys
import unittest

TOOLS = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))

import t2_spike  # noqa: E402


def _runtime_available(lang: str) -> bool:
    if t2_spike.declared_level(lang) != "L2":
        return False
    cmd = t2_spike.RUNTIME_COMMANDS.get(lang)
    return bool(cmd and shutil.which(cmd))


class ReviewFixTests(unittest.TestCase):
    def _skip_if_missing(self, lang: str) -> None:
        if not _runtime_available(lang):
            self.skipTest(f"runtime for {lang} not available")

    def _worker(self, lang: str):
        self._skip_if_missing(lang)
        try:
            return t2_spike.Worker(lang)
        except FileNotFoundError as exc:
            self.skipTest(f"worker command unavailable for {lang}: {exc}")

    def test_go_unknown_call_returns_error(self):
        self._skip_if_missing("go")
        w = self._worker("go")
        try:
            w.call("initialize", {"protocol": "meld-t2/1", "lang": "go", "caps": ["values"]})
            with self.assertRaises(t2_spike.WorkerError) as ctx:
                w.call("call", {"fn": "nope"})
            self.assertIn(ctx.exception.code, {"E_NOT_PROVIDED", "UnknownBinding", "RuntimeError"})
        finally:
            w.close()

    def test_rust_unknown_call_returns_error(self):
        self._skip_if_missing("rust")
        w = self._worker("rust")
        try:
            w.call("initialize", {"protocol": "meld-t2/1", "lang": "rust", "caps": ["values"]})
            with self.assertRaises(t2_spike.WorkerError) as ctx:
                w.call("call", {"fn": "nope"})
            self.assertEqual(ctx.exception.code, "E_NOT_PROVIDED")
        finally:
            w.close()

    def test_zig_unknown_call_returns_error(self):
        self._skip_if_missing("zig")
        w = self._worker("zig")
        try:
            w.call("initialize", {"protocol": "meld-t2/1", "lang": "zig", "caps": ["values"]})
            with self.assertRaises(t2_spike.WorkerError) as ctx:
                w.call("call", {"fn": "nope"})
            self.assertEqual(ctx.exception.code, "E_NOT_PROVIDED")
        finally:
            w.close()

    def test_go_eval_preserves_integral_float(self):
        self._skip_if_missing("go")
        w = self._worker("go")
        try:
            w.call("initialize", {"protocol": "meld-t2/1", "lang": "go", "caps": ["eval"]})
            res = w.call("eval", {"code": "1.0"})
            self.assertEqual(res["value"], 1.0)
        finally:
            w.close()

    def test_go_execute_exports_and_fetch(self):
        self._skip_if_missing("go")
        w = self._worker("go")
        try:
            w.call("initialize", {"protocol": "meld-t2/1", "lang": "go", "caps": ["values", "stdout"]})
            res = w.call("execute", {"code": 'meld_export("x", "{\\"$int\\":\\"7\\"}")'})
            self.assertEqual(res.get("exports"), [{"name": "x", "value": {"$int": "7"}}])
            fetched = w.call("fetch", {"name": "x"})
            self.assertEqual(fetched["value"], {"$int": "7"})
        finally:
            w.close()

    def test_go_import_binding_visible_in_eval(self):
        self._skip_if_missing("go")
        w = self._worker("go")
        try:
            w.call("initialize", {"protocol": "meld-t2/1", "lang": "go", "caps": ["values", "eval"]})
            w.call("import", {"name": "x", "value": {"$int": "7"}})
            res = w.call("eval", {"code": "x"})
            self.assertEqual(res["value"], {"$int": "7"})
        finally:
            w.close()

    def test_c_import_binding_visible_in_execute(self):
        self._skip_if_missing("c")
        w = self._worker("c")
        try:
            w.call("initialize", {"protocol": "meld-t2/1", "lang": "c", "caps": ["values", "stdout"]})
            w.call("import", {"name": "x", "value": {"$int": "7"}})
            res = w.call("execute", {"code": 'char *s=NULL; if(meld_encode(&x,&s)==0){MELD_PRINT("%s\\n",s); free(s);} '})
            stdout = res.get("stdout", [])
            self.assertEqual(len(stdout), 1)
            self.assertIn(stdout[0].replace(" ", ""), ['{"$int":"7"}'])
        finally:
            w.close()

    def test_cpp_import_binding_visible_in_execute(self):
        self._skip_if_missing("cpp")
        w = self._worker("cpp")
        try:
            w.call("initialize", {"protocol": "meld-t2/1", "lang": "cpp", "caps": ["values", "stdout"]})
            w.call("import", {"name": "x", "value": {"$int": "7"}})
            res = w.call("execute", {"code": 'char *s=NULL; if(meld_encode(&x,&s)==0){MELD_PRINT("%s\\n",s); free(s);} '})
            stdout = res.get("stdout", [])
            self.assertEqual(len(stdout), 1)
            self.assertIn(stdout[0].replace(" ", ""), ['{"$int":"7"}'])
        finally:
            w.close()

    def test_rust_import_binding_visible_in_execute(self):
        self._skip_if_missing("rust")
        w = self._worker("rust")
        try:
            w.call("initialize", {"protocol": "meld-t2/1", "lang": "rust", "caps": ["values", "stdout"]})
            w.call("import", {"name": "x", "value": {"$int": "7"}})
            res = w.call("execute", {"code": 'println!("{}", x);'})
            stdout = res.get("stdout", [])
            self.assertEqual(len(stdout), 1)
            self.assertIn(stdout[0].replace(" ", ""), ['{"$int":"7"}'])
        finally:
            w.close()

    def test_zig_import_binding_visible_in_execute(self):
        self._skip_if_missing("zig")
        w = self._worker("zig")
        try:
            w.call("initialize", {"protocol": "meld-t2/1", "lang": "zig", "caps": ["values", "stdout"]})
            w.call("import", {"name": "x", "value": {"$int": "7"}})
            res = w.call("execute", {"code": 'try std.io.getStdOut().writer().print("{s}\\n", .{x});'})
            self.assertEqual(res.get("stdout"), ['{"$int":"7"}'])
        finally:
            w.close()


if __name__ == "__main__":
    unittest.main()
