#!/usr/bin/env python3
"""L2 spike T2 conformance and round-trip driver.

Extends tools/t2_ref.py with bash/c/cpp workers. A language participates only
when its checked-in pack.toml declares level = "L2" and its runtime resolves.
"""
from __future__ import annotations

import base64
import json
import queue
import shutil
import subprocess
import sys
import threading
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# JUDGMENT CALL: this is a diagnostic harness ceiling, not a product timeout.
# The bash worker chains several stdlib-only Python codec subprocesses per
# request; slower CI runners can need more than 10s for the eval round-trip.
READ_TIMEOUT = 30.0

def _worker_path(relative: str) -> str:
    return (ROOT / relative).as_posix()


WORKERS = {
    "python": ["python3", "-u", _worker_path("packs/python/worker.py")],
    "javascript": ["node", _worker_path("packs/javascript/worker.js")],
    "lua": ["lua", _worker_path("packs/lua/worker.lua")],
    "bash": ["sh", _worker_path("packs/bash/worker.sh")],
    "c": ["sh", _worker_path("packs/c/run_worker.sh")],
    "cpp": ["sh", _worker_path("packs/cpp/run_worker.sh")],
    "typescript": ["sh", _worker_path("packs/typescript/run_worker.sh")],
    "tsx": ["sh", _worker_path("packs/tsx/run_worker.sh")],
    "json": ["py3l2", "-u", _worker_path("packs/json/worker.py")],
    "toml": ["py3l2", "-u", _worker_path("packs/toml/worker.py")],
    "yaml": ["py3l2", "-u", _worker_path("packs/yaml/worker.py")],
    "css": ["py3l2", "-u", _worker_path("packs/css/worker.py")],
    "html": ["py3l2", "-u", _worker_path("packs/html/worker.py")],
    "markdown": ["py3l2", "-u", _worker_path("packs/markdown/worker.py")],
    "sql": ["py3l2", "-u", _worker_path("packs/sql/worker.py")],
    "solidity": ["py3l2", "-u", _worker_path("packs/solidity/worker.py")],
    "java": ["java", _worker_path("packs/java/Worker.java")],
    "scala": ["scala", _worker_path("packs/scala/Worker.scala")],
    "csharp": ["sh", _worker_path("packs/csharp/run_worker.sh")],
    "rust": ["sh", _worker_path("packs/rust/run_worker.sh")],
    "go": ["sh", _worker_path("packs/go/run_worker.sh")],
    "zig": ["sh", _worker_path("packs/zig/run_worker.sh")],
    "ruby": ["sh", _worker_path("packs/ruby/run_worker.sh")],
    "php": ["sh", _worker_path("packs/php/run_worker.sh")],
    "r": ["sh", _worker_path("packs/r/run_worker.sh")],
    "haskell": ["sh", _worker_path("packs/haskell/run_worker.sh")],
    "ocaml": ["sh", _worker_path("packs/ocaml/run_worker.sh")],
    "dart": ["sh", _worker_path("packs/dart/run_worker.sh")],
}

def _first_runtime(*commands: str) -> str:
    """Pick the first installed compiler name; keep a stable diagnostic default."""
    for command in commands:
        if shutil.which(command) is not None:
            return command
    return commands[0]


RUNTIME_COMMANDS = {
    "python": "python3",
    "javascript": "node",
    "lua": "lua",
    "bash": "sh",
    "c": _first_runtime("gcc", "cc"),
    "cpp": _first_runtime("g++", "c++"),
    "typescript": "tsc",
    "tsx": "tsc",
    "json": "py3l2",
    "toml": "py3l2",
    "yaml": "py3l2",
    "css": "py3l2",
    "html": "py3l2",
    "markdown": "py3l2",
    "sql": "py3l2",
    "solidity": "solc",
    "java": "java",
    "scala": "scala",
    "csharp": "mono",
    "rust": "rustc",
    "go": "go",
    "zig": "zig",
    "ruby": "ruby",
    "php": "php",
    "r": "Rscript",
    "haskell": "runghc",
    "ocaml": "ocamlc",
    "dart": "dart",
}

PRINT_CODE = {
    "python": "print('{lang}-1')\nprint('{lang}-2')",
    "javascript": "console.log('{lang}-1'); console.log('{lang}-2');",
    "lua": "print('{lang}-1')\nprint('{lang}-2')",
    "bash": "echo '{lang}-1'; echo '{lang}-2'",
    "c": 'puts("{lang}-1"); puts("{lang}-2");',
    "cpp": 'puts("{lang}-1"); puts("{lang}-2");',
    "typescript": "console.log('{lang}-1'); console.log('{lang}-2');",
    "tsx": "console.log('{lang}-1'); console.log('{lang}-2');",
    "json": '"json-1"\n"json-2"',
    "toml": 'a = "toml-1"\nb = "toml-2"',
    "yaml": "yaml-1\nyaml-2",
    # Braces are doubled because check_stdout applies .format(lang=lang).
    "css": 'a {{ color: css-1; }}\nb {{ color: css-2; }}',
    "html": '<p id="html-1">html-1</p>\n<p id="html-2">html-2</p>',
    "markdown": "markdown-1\nmarkdown-2",
    "sql": "SELECT 1 AS n;\nSELECT 'two' AS s;",
    # Braces are doubled because check_stdout applies .format(lang=lang).
    "solidity": (
        "// SPDX-License-Identifier: UNLICENSED\n"
        "pragma solidity ^0.8.0;\n"
        "contract Answer {{\n"
        "    function value() public pure returns (uint256) {{ return 7; }}\n"
        "}}\n"
    ),
    "java": 'System.out.println("{lang}-1"); System.out.println("{lang}-2");',
    "scala": 'println("{lang}-1"); println("{lang}-2")',
    "csharp": 'System.Console.WriteLine("{lang}-1"); System.Console.WriteLine("{lang}-2");',
    "rust": 'println!("{lang}-1"); println!("{lang}-2");',
    "go": 'fmt.Println("{lang}-1"); fmt.Println("{lang}-2")',
    "zig": 'const w = std.io.getStdOut().writer(); try w.print("{lang}-1\\n", .{{}}); try w.print("{lang}-2\\n", .{{}});',
    "ruby": 'puts "{lang}-1"\nputs "{lang}-2"',
    "php": 'echo "{lang}-1", PHP_EOL; echo "{lang}-2", PHP_EOL;',
    "r": 'cat("{lang}-1\\n"); cat("{lang}-2\\n")',
    "haskell": 'putStrLn "{lang}-1"\nputStrLn "{lang}-2"',
    "ocaml": 'print_endline "{lang}-1"; print_endline "{lang}-2"',
    "dart": 'print("{lang}-1"); print("{lang}-2");',
}

# Declarative packs render their own source syntax instead of printing the
# language name; these packs declare the exact canonical lines they emit.
STDOUT_EXPECT: dict[str, list[str]] = {}

ERROR_CODE = {
    "python": "raise ValueError('boom')",
    "javascript": "throw new Error('boom');",
    "lua": "error('boom')",
    "bash": "echo boom >&2; exit 7",
    "c": 'meld_error("boom");',
    "cpp": 'meld_error("boom");',
    "typescript": "throw new Error('boom');",
    "tsx": "throw new Error('boom');",
    "json": "[unterminated boom",
    "toml": "[unterminated boom",
    "yaml": "[unterminated boom",
    "css": "[unterminated boom",
    "html": "[unterminated boom",
    "markdown": "[unterminated boom",
    "sql": "SELECT boom;",
    "solidity": "boom;",
    "java": 'throw new RuntimeException("boom");',
    "scala": 'throw new RuntimeException("boom")',
    "csharp": 'throw new System.Exception("boom");',
    "rust": 'panic!("boom");',
    "go": 'panic("boom")',
    "zig": '@panic("boom");',
    "ruby": 'raise "boom"',
    "php": 'throw new Exception("boom");',
    "r": 'stop("boom")',
    "haskell": 'error "boom"',
    "ocaml": 'failwith "boom"',
    "dart": 'throw Exception("boom");',
}

STDOUT_EXPECT.update({
    "json": ["json-1", "json-2"],
    "toml": ['a = "toml-1"', 'b = "toml-2"'],
    "yaml": ["yaml-1", "yaml-2"],
    "css": ["a { color: css-1; }", "b { color: css-2; }"],
    "html": ['<p id="html-1">html-1</p>', '<p id="html-2">html-2</p>'],
    "markdown": ["<h1>markdown-1</h1>", "<h1>markdown-2</h1>"],
    "sql": ['{"$map":{"n":{"$int":"1"}}}', '{"$map":{"s":"two"}}'],
    "solidity": ['{"contracts":{"Answer":{"abi":[{"inputs":[],"name":"value","outputs":[{"internalType":"uint256","name":"","type":"uint256"}],"stateMutability":"pure","type":"function"}],"bin":"6080604052348015600e575f5ffd5b5060af80601a5f395ff3fe6080604052348015600e575f5ffd5b50600436106026575f3560e01c80633fa4f24514602a575b5f5ffd5b60306044565b604051603b91906062565b60405180910390f35b5f6007905090565b5f819050919050565b605c81604c565b82525050565b5f60208201905060735f8301846055565b9291505056fea2646970667358221220239b512b772cbef9a29d7c6dea76e399dc542aa6f5b9350576c1198518af3eb364736f6c63430008270033"}},"version":"0.8.39+commit.ce47f2c8.Linux.g++"}'],
})

VECTORS = {
    "null": None,
    "bool": True,
    "int": "42",
    "bigint": "123456789012345678901234567890",
    "float": 1.5,
    "string": "hello",
    "bytes": {"$bytes": base64.b64encode(b"\x00\x01\xfe").decode("ascii")},
    "list": ["1", "2", "3"],
    "map": {"$map": {"a": "7", "b": "hello"}},
    "variant": {"$variant": {"case": "some", "value": "1"}},
    "option": {"$some": "5"},
    "ok": {"$ok": "6"},
    "err": {"$err": "bad"},
    "handle": {"$handle": {"id": "h1", "resource": "Db", "borrow": True}},
    "fn": {"$fn": "r0:produce"},
}

# VECTORS above are the plan's legacy bare-decimal-string set. spec/value-model.md
# §1.1 requires new code to emit tagged $int values; reference packs correctly
# normalize the legacy inputs to that canonical form. Spike packs must preserve
# both forms exactly, so the matrix checks both sets without equating them.
SPEC_VECTORS = {
    **VECTORS,
    "int": {"$int": "42"},
    "bigint": {"$int": "123456789012345678901234567890"},
    "list": [{"$int": "1"}, {"$int": "2"}, {"$int": "3"}],
    "map": {"$map": {"a": {"$int": "7"}, "b": "hello"}},
    "variant": {"$variant": {"case": "some", "value": {"$int": "1"}}},
    "option": {"$some": {"$int": "5"}},
    "ok": {"$ok": {"$int": "6"}},
}

REFERENCE_LANGS = {"python", "javascript", "lua"}

# Shipped L2 packs disagree on the int wire form: python emits the spec's $int
# tag, while javascript/lua emit the legacy bare decimal string. Neither is
# faked here; each reference pack is checked against the form it actually
# emits. Spike packs preserve the incoming wire form, so they are checked
# against both sets.
REFERENCE_VECTORS = {
    "python": SPEC_VECTORS,
    "javascript": VECTORS,
    "lua": VECTORS,
}
REFERENCE_VECTOR_LABELS = {
    "python": "spec",
    "javascript": "legacy",
    "lua": "legacy",
}


class WorkerError(Exception):
    def __init__(self, obj):
        self.message = obj.get("message", str(obj))
        super().__init__(self.message)
        self.code = obj.get("code", "Unknown")
        self.obj = obj


class Worker:
    def __init__(self, lang: str):
        self.lang = lang
        self.proc = subprocess.Popen(
            WORKERS[lang],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
            cwd=ROOT,
        )
        self.next_id = 1
        # Reader threads keep a silent worker from blocking unittest forever and
        # close every pipe when the worker is done.
        self._lines: queue.Queue[str | None] = queue.Queue()
        self._stderr: list[str] = []
        self._stdout_thread = threading.Thread(target=self._read_stdout, daemon=True)
        self._stderr_thread = threading.Thread(target=self._read_stderr, daemon=True)
        self._stdout_thread.start()
        self._stderr_thread.start()

    def _read_stdout(self) -> None:
        try:
            while True:
                line = self.proc.stdout.readline()
                if not line:
                    break
                self._lines.put(line)
        finally:
            self._lines.put(None)

    def _read_stderr(self) -> None:
        try:
            while True:
                chunk = self.proc.stderr.read(4096)
                if not chunk:
                    break
                self._stderr.append(chunk)
        except Exception:
            pass

    def call(self, method: str, params: dict) -> dict:
        rid = self.next_id
        self.next_id += 1
        self.proc.stdin.write(
            json.dumps({"id": rid, "method": method, "params": params}) + "\n"
        )
        self.proc.stdin.flush()
        try:
            line = self._lines.get(timeout=READ_TIMEOUT)
        except queue.Empty:
            if self.proc.poll() is None:
                self.proc.kill()
            self._stderr_thread.join(timeout=0.5)
            stderr = "".join(self._stderr).strip()
            message = f"{self.lang}: no response within {READ_TIMEOUT}s"
            if stderr:
                message = f"{message}; stderr: {stderr}"
            raise WorkerError(
                {"code": "WorkerTimeout", "message": message}
            )
        if line is None:
            self._stderr_thread.join(timeout=0.5)
            stderr = "".join(self._stderr)
            raise WorkerError(
                {"code": "WorkerCrashed", "message": f"worker closed stdout: {stderr}"}
            )
        msg = json.loads(line)
        if "error" in msg:
            raise WorkerError(msg["error"])
        return msg.get("result", {})

    def close(self):
        try:
            self.call("shutdown", {})
        except Exception:
            pass
        try:
            self.proc.stdin.close()
        except Exception:
            pass
        try:
            self.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait(timeout=5)
        for stream in (self.proc.stdout, self.proc.stderr):
            try:
                stream.close()
            except Exception:
                pass
        self._stdout_thread.join(timeout=1)
        self._stderr_thread.join(timeout=1)


def declared_level(lang: str) -> str:
    manifest = ROOT / "packs" / lang / "pack.toml"
    if not manifest.is_file():
        return "missing"
    with manifest.open("rb") as handle:
        return tomllib.load(handle).get("level", "?")


def available_langs() -> list[str]:
    result = []
    for lang in sorted(WORKERS):
        level = declared_level(lang)
        if level != "L2":
            print(f"SKIP {lang}: level is {level}")
            continue
        command = RUNTIME_COMMANDS[lang]
        if shutil.which(command) is None:
            print(f"SKIP {lang}: runtime {command!r} is not on PATH")
            continue
        result.append(lang)
    return result


def check_initialize(lang):
    w = Worker(lang)
    try:
        res = w.call(
            "initialize",
            {"protocol": "meld-t2/1", "lang": lang, "caps": ["values", "stdout"]},
        )
        assert res["protocol"] == "meld-t2/1", res
        assert res["level"] == "L2", res
        print(f"{lang}: initialize ok (level={res['level']})")
    finally:
        w.close()


def check_stdout(lang):
    w = Worker(lang)
    try:
        w.call("initialize", {"protocol": "meld-t2/1", "lang": lang})
        code = PRINT_CODE[lang].format(lang=lang)
        res = w.call("execute", {"region_id": "r0", "code": code, "env": {}})
        expected = STDOUT_EXPECT.get(lang, [f"{lang}-1", f"{lang}-2"])
        assert res["stdout"] == expected, (lang, res)
        print(f"{lang}: execute stdout ok ({res['stdout']})")
    finally:
        w.close()


def check_error(lang):
    w = Worker(lang)
    try:
        w.call("initialize", {"protocol": "meld-t2/1", "lang": lang})
        try:
            w.call(
                "execute", {"region_id": "r0", "code": ERROR_CODE[lang], "env": {}}
            )
        except WorkerError as exc:
            assert "boom" in exc.message, exc.message
            print(f"{lang}: error propagation ok ({exc.code})")
            return
        raise AssertionError(f"{lang}: expected a structured error")
    finally:
        w.close()


def check_roundtrip(dst: str, vectors: dict, label: str):
    w = Worker(dst)
    try:
        w.call("initialize", {"protocol": "meld-t2/1", "lang": dst})
        failures = []
        for name, wire in vectors.items():
            binding = f"v_{name}"
            w.call("import", {"name": binding, "value": wire})
            out = w.call("fetch", {"name": binding})["value"]
            if out != wire:
                failures.append(f"{name}: expected {wire!r}, got {out!r}")
        if failures:
            print(f"{dst}: {label} FAIL " + "; ".join(failures))
            return False
        print(f"{dst}: {label} round-trip ok ({len(vectors)} values)")
        return True
    finally:
        w.close()


def run_matrix() -> int:
    available = available_langs()
    if not available:
        print("t2 spike harness: SKIPPED (no L2 runtimes available)")
        return 0
    problems = 0
    print("\n-- initialize --")
    for lang in available:
        try:
            check_initialize(lang)
        except Exception as exc:  # noqa: BLE001
            print(f"{lang}: initialize FAIL ({exc})")
            problems += 1
    print("\n-- stdout --")
    for lang in available:
        try:
            check_stdout(lang)
        except Exception as exc:  # noqa: BLE001
            print(f"{lang}: stdout FAIL ({exc})")
            problems += 1
    print("\n-- errors --")
    for lang in available:
        try:
            check_error(lang)
        except Exception as exc:  # noqa: BLE001
            print(f"{lang}: error FAIL ({exc})")
            problems += 1
    print("\n-- 15-vector round-trip --")
    for lang in available:
        sets = (
            [(REFERENCE_VECTOR_LABELS[lang], REFERENCE_VECTORS[lang])]
            if lang in REFERENCE_LANGS
            else [("legacy", VECTORS), ("spec", SPEC_VECTORS)]
        )
        for label, vectors in sets:
            try:
                if not check_roundtrip(lang, vectors, label):
                    problems += 1
            except Exception as exc:  # noqa: BLE001
                print(f"{lang}: {label} round-trip FAIL ({exc})")
                problems += 1
    print(f"\nt2 spike harness: {problems} problem(s)")
    return problems


def main() -> int:
    return 1 if run_matrix() else 0


if __name__ == "__main__":
    sys.exit(main())
