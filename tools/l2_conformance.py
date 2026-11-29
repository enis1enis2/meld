#!/usr/bin/env python3
"""Shared runner for per-pack T2 conformance fixtures.

Each promoted pack owns a tests/conformance.json with 15 wire cases plus
behavioural cases. The runner speaks the same JSON-line protocol as
tools/t2_spike.py and never unwraps a result twice: Worker.call already
returns the reply's ``result`` object, so values live at ``reply["value"]``.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

from t2_spike import Worker, WorkerError  # noqa: E402


def binding_name(case_name: str) -> str:
    return "v_" + re.sub(r"[^A-Za-z0-9_]", "_", case_name)


def _region(case: dict) -> dict:
    return {"region_id": case["region_id"]} if "region_id" in case else {}


def _matches_error(exc: WorkerError, expect: dict) -> bool:
    return (
        exc.code == expect.get("error_code")
        and expect.get("error_contains", "") in exc.message
    )


def run_pack_conformance(lang: str, cases_path: Path) -> int:
    cases = json.loads(Path(cases_path).read_text(encoding="utf-8"))
    assert cases["protocol"] == "meld-t2/1", cases
    assert cases["level"] == "L2", cases
    wire_cases = [case for case in cases["cases"] if "wire" in case]
    assert len(wire_cases) == 15, len(wire_cases)

    worker = Worker(lang)
    failures = 0
    try:
        reply = worker.call("initialize", {"protocol": "meld-t2/1", "lang": lang})
        if reply.get("level") == "L2":
            print("initialize: ok")
        else:
            print(f"initialize: FAIL ({reply})")
            failures += 1

        for case in cases["cases"]:
            name = case["name"]
            expect = case.get("expect", {})
            params: dict = {}
            try:
                if "wire" in case:
                    binding = binding_name(name)
                    worker.call("import", {"name": binding, "value": case["wire"]})
                    reply = worker.call("fetch", {"name": binding})
                    ok = reply.get("value") == case["wire"]
                elif "eval" in case:
                    params = {"code": case["eval"], **_region(case)}
                    reply = worker.call("eval", params)
                    ok = reply.get("value") == expect["value"]
                elif "call" in case:
                    params = {**case["call"], **_region(case)}
                    reply = worker.call("call", params)
                    ok = reply.get("value") == expect["value"]
                elif "drop" in case:
                    params = {**case["drop"], **_region(case)}
                    reply = worker.call("drop", params)
                    ok = reply.get("ok") is True
                else:
                    params = {
                        "region_id": case.get("region_id", name),
                        "code": case["code"],
                        "env": case.get("env", {}),
                    }
                    reply = worker.call("execute", params)
                    ok = reply.get("stdout") == expect["stdout"]
            except WorkerError as exc:
                ok = "error_code" in expect and _matches_error(exc, expect)
                reply = {"error": exc.obj}
            status = "ok" if ok else "FAIL"
            print(f"{name}: {status} ({reply})")
            if not ok:
                failures += 1
    finally:
        worker.close()
    print(f"{lang} conformance: {failures} failure(s)")
    return 1 if failures else 0


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 2:
        print("usage: l2_conformance.py <lang> <conformance.json>")
        return 2
    return run_pack_conformance(args[0], Path(args[1]))


if __name__ == "__main__":
    raise SystemExit(main())
