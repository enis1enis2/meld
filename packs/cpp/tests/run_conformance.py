#!/usr/bin/env python3
"""Replay tests/conformance.json against the C worker over the T2 wire protocol."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parents[2] / "tools"
sys.path.insert(0, str(TOOLS))

from t2_spike import Worker, WorkerError  # noqa: E402


def binding_name(case_name: str) -> str:
    return "v_" + re.sub(r"[^A-Za-z0-9_]", "_", case_name)


def main() -> int:
    cases = json.loads((HERE / "conformance.json").read_text(encoding="utf-8"))
    assert cases["protocol"] == "meld-t2/1", cases
    assert cases["level"] == "L2", cases
    wire_cases = [case for case in cases["cases"] if "wire" in case]
    assert len(wire_cases) == 15, len(wire_cases)

    worker = Worker("cpp")
    failures = 0
    try:
        reply = worker.call("initialize", {"protocol": "meld-t2/1", "lang": "cpp"})
        if reply.get("level") == "L2":
            print("initialize: ok")
        else:
            print(f"initialize: FAIL ({reply})")
            failures += 1

        for case in cases["cases"]:
            name = case["name"]
            expect = case.get("expect", {})
            try:
                if "eval" in case:
                    reply = worker.call(
                        "eval", {"region_id": name, "code": case["eval"]}
                    )
                    ok = reply.get("value") == expect["value"]
                elif "wire" in case:
                    binding = binding_name(name)
                    worker.call("import", {"name": binding, "value": case["wire"]})
                    reply = worker.call("fetch", {"name": binding})
                    ok = reply.get("value") == case["wire"]
                else:
                    reply = worker.call(
                        "execute",
                        {"region_id": name, "code": case["code"], "env": {}},
                    )
                    ok = reply.get("stdout") == expect["stdout"]
            except WorkerError as exc:
                if "error_code" in expect:
                    ok = (exc.code == expect["error_code"]
                          and expect["error_contains"] in exc.message)
                    reply = {"error": exc.obj}
                else:
                    ok = False
                    reply = {"error": exc.obj}
            status = "ok" if ok else "FAIL"
            print(f"{name}: {status} ({reply})")
            if not ok:
                failures += 1
    finally:
        worker.close()
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
