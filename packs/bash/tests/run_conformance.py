#!/usr/bin/env python3
"""Replay tests/conformance.json against worker.sh over the T2 wire protocol.

JUDGMENT CALL: this is a pack-owned test harness, not registry tooling.
`packtool` never executes it (or any pack payload); running it is an explicit
developer action, as with any other test suite.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
PACK = HERE.parent


def binding_name(case_name: str) -> str:
    return "v_" + re.sub(r"[^A-Za-z0-9_]", "_", case_name)


def main() -> int:
    cases = json.loads((HERE / "conformance.json").read_text(encoding="utf-8"))
    assert cases["protocol"] == "meld-t2/1", cases
    assert cases["level"] == "L2", cases
    wire_cases = [case for case in cases["cases"] if "wire" in case]
    assert len(wire_cases) == 15, len(wire_cases)
    proc = subprocess.Popen(
        ["sh", str(PACK / "worker.sh")],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, bufsize=1, cwd=PACK,
    )
    next_id = 1

    def call(method: str, params: dict) -> dict:
        nonlocal next_id
        rid = next_id
        next_id += 1
        proc.stdin.write(json.dumps({"id": rid, "method": method, "params": params}) + "\n")
        proc.stdin.flush()
        line = proc.stdout.readline()
        if not line:
            raise RuntimeError(f"worker closed stdout: {proc.stderr.read()}")
        msg = json.loads(line)
        assert msg["id"] == rid, msg
        return msg

    failures = 0
    try:
        hello = call("initialize", {"protocol": "meld-t2/1", "lang": "bash"})
        assert hello["result"]["level"] == "L2", hello
        print("initialize: ok")
        for case in cases["cases"]:
            expect = case.get("expect", {})
            if "eval" in case:
                reply = call("eval", {"region_id": case["name"], "code": case["eval"]})
                ok = reply.get("result", {}).get("value") == expect["value"]
            elif "wire" in case:
                binding = binding_name(case["name"])
                call("import", {"name": binding, "value": case["wire"]})
                reply = call("fetch", {"name": binding})
                got = reply.get("result", {}).get("value")
                ok = got == case["wire"]
            else:
                reply = call("execute", {
                    "region_id": case["name"], "code": case["code"], "env": {},
                })
                if "stdout" in expect:
                    ok = reply.get("result", {}).get("stdout") == expect["stdout"]
                elif "value" in expect:
                    ok = reply.get("result", {}).get("value") == expect["value"]
                else:
                    err = reply.get("error", {})
                    ok = (err.get("code") == expect["error_code"]
                          and expect["error_contains"] in err.get("message", ""))
            print(f"{case['name']}: {'ok' if ok else 'FAIL'} ({reply})")
            failures += 0 if ok else 1
        call("shutdown", {})
    finally:
        for stream in (proc.stdin, proc.stdout, proc.stderr):
            try:
                stream.close()
            except Exception:
                pass
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
