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

    def test_dynamic_packs_reject_unknown_call(self):
        for lang in ("php", "ruby", "r", "haskell", "ocaml", "dart"):
            with self.subTest(lang=lang):
                w = self._worker(lang)
                try:
                    w.call("initialize",
                           {"protocol": "meld-t2/1", "lang": lang, "caps": ["values"]})
                    with self.assertRaises(t2_spike.WorkerError) as ctx:
                        w.call("call", {"fn": "nope"})
                    self.assertEqual(ctx.exception.code, "E_NOT_PROVIDED")
                    with self.assertRaises(t2_spike.WorkerError) as ctx:
                        w.call("call", {})
                    self.assertEqual(ctx.exception.code, "E_PROTOCOL")
                    produced = w.call("call", {"fn": {"$fn": "produce"}, "args": []})
                    self.assertEqual(produced.get("value"), {"$int": "7"})
                finally:
                    w.close()

    def test_java_import_binding_visible_in_execute(self):
        self._skip_if_missing("java")
        w = self._worker("java")
        try:
            w.call("initialize",
                   {"protocol": "meld-t2/1", "lang": "java", "caps": ["values", "stdout", "eval"]})
            w.call("import", {"name": "x", "value": {"$int": "7"}})
            res = w.call("execute", {"code": 'System.out.println("value=" + x);'})
            self.assertEqual(res.get("stdout"), ["value=7"])
        finally:
            w.close()

    def test_java_eval_preserves_float_and_int(self):
        self._skip_if_missing("java")
        w = self._worker("java")
        try:
            w.call("initialize",
                   {"protocol": "meld-t2/1", "lang": "java", "caps": ["values", "eval"]})
            self.assertEqual(w.call("eval", {"code": "1.5"})["value"], 1.5)
            self.assertEqual(w.call("eval", {"code": "2.0"})["value"], 2.0)
            self.assertEqual(w.call("eval", {"code": "20"})["value"], {"$int": "20"})
        finally:
            w.close()

    def test_java_exports_are_fetched(self):
        self._skip_if_missing("java")
        w = self._worker("java")
        try:
            w.call("initialize",
                   {"protocol": "meld-t2/1", "lang": "java", "caps": ["values", "stdout"]})
            w.call("import", {"name": "x", "value": {"$int": "7"}})
            res = w.call("execute", {"code": 'EXPORTS.put("y", x + 1);'})
            self.assertEqual(res.get("exports"), [{"name": "y", "value": {"$int": "8"}}])
            self.assertEqual(w.call("fetch", {"name": "y"})["value"], {"$int": "8"})
        finally:
            w.close()

    def test_java_stdout_keeps_interior_blank_lines(self):
        self._skip_if_missing("java")
        w = self._worker("java")
        try:
            w.call("initialize",
                   {"protocol": "meld-t2/1", "lang": "java", "caps": ["stdout"]})
            res = w.call("execute", {
                "code": 'System.out.println("one"); System.out.println(""); System.out.println("two");',
            })
            self.assertEqual(res.get("stdout"), ["one", "", "two"])
        finally:
            w.close()

    def test_typescript_transpiles_and_isolates_regions(self):
        for lang in ("typescript", "tsx"):
            with self.subTest(lang=lang):
                w = self._worker(lang)
                try:
                    w.call("initialize",
                           {"protocol": "meld-t2/1", "lang": lang, "caps": ["values", "eval"]})
                    first = w.call("execute", {
                        "region_id": "a",
                        "code": "const same: number = 1; console.log('a=' + same);",
                    })
                    second = w.call("execute", {
                        "region_id": "b",
                        "code": "const same: number = 2; console.log('b=' + same);",
                    })
                    self.assertEqual(first.get("stdout"), ["a=1"])
                    self.assertEqual(second.get("stdout"), ["b=2"])
                    self.assertEqual(
                        w.call("eval", {"code": "1.5 as number"})["value"], 1.5)
                finally:
                    w.close()

    def test_typescript_import_export_and_tsx_jsx(self):
        w = self._worker("typescript")
        try:
            w.call("initialize",
                   {"protocol": "meld-t2/1", "lang": "typescript", "caps": ["values", "stdout"]})
            w.call("import", {"name": "x", "value": {"$int": "7"}})
            w.call("execute", {"region_id": "r", "code": "globalThis.out = x;"})
            self.assertEqual(w.call("fetch", {"name": "out"})["value"], {"$int": "7"})
        finally:
            w.close()
        w = self._worker("tsx")
        try:
            w.call("initialize",
                   {"protocol": "meld-t2/1", "lang": "tsx", "caps": ["values", "stdout"]})
            res = w.call("execute", {
                "region_id": "jsx",
                "code": 'const el = <div id="a">hi</div>; console.log(el.type);',
            })
            self.assertEqual(res.get("stdout"), ["div"])
        finally:
            w.close()


if __name__ == "__main__":
    unittest.main()
