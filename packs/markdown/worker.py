#!/usr/bin/env python3
"""Meld T2 worker for the markdown pack (declarative L2 semantics)."""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from meld_marshal import decode, encode  # noqa: E402
from parser import EVAL_RENDER, parse, render  # noqa: E402

PROTOCOL = "meld-t2/1"
LEVEL = "L2"
CAPS = ["values", "stdout", "eval"]
NAMESPACE: dict = {}
HANDLES: dict = {}
NAMESPACE["produce"] = lambda: 7


class WorkerError(Exception):
    def __init__(self, code, message, source=None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.source = source

    def obj(self):
        return {"code": self.code, "message": self.message, "source": self.source}


def initialize(params):
    if params.get("protocol") != PROTOCOL:
        raise WorkerError("E_PROTOCOL", f"expected {PROTOCOL}, got {params.get('protocol')!r}")
    return {"protocol": PROTOCOL, "level": LEVEL, "caps": CAPS}


def _run(code, region_id):
    try:
        return parse(code)
    except Exception as exc:  # noqa: BLE001 - protocol requires a typed error
        raise WorkerError(
            "RuntimeError",
            f"{type(exc).__name__}: {exc} in {code!r}",
            {"region_id": region_id, "lang": "markdown"},
        ) from exc


def execute(params):
    docs = _run(params.get("code", ""), params.get("region_id", ""))
    return {"stdout": render(docs), "exports": []}


def evaluate(params):
    docs = _run(params.get("code", ""), params.get("region_id", ""))
    value = render(docs)[-1] if (EVAL_RENDER and docs) else (docs[-1] if docs else None)
    path = params.get("path")
    if path:
        for part in str(path).strip("/").split("/"):
            if not part:
                continue
            if isinstance(value, dict) and part in value:
                value = value[part]
            elif isinstance(value, list) and part.isdigit():
                value = value[int(part)]
            else:
                raise WorkerError("UnknownBinding", f"no path segment {part!r}")
    return {"value": encode(value)}


def import_value(params):
    # Imported wire is stored verbatim so both integer wire forms round-trip.
    NAMESPACE[params["name"]] = params["value"]
    return {"ok": True}


def fetch(params):
    name = params["name"]
    if name not in NAMESPACE:
        raise WorkerError("UnknownBinding", f"no binding named {name!r}")
    return {"value": NAMESPACE[name]}


def call(params):
    target = params.get("fn")
    name = target.get("$fn") if isinstance(target, dict) else target
    fn = NAMESPACE.get(name)
    if not callable(fn):
        raise WorkerError("TypeMismatch", f"{name!r} is not callable")
    args = [decode(a) for a in params.get("args", [])]
    return {"value": encode(fn(*args))}


def drop(params):
    HANDLES.pop(params.get("handle_id"), None)
    return {"ok": True}


def shutdown():
    return {"ok": True}


DISPATCH = {
    "initialize": initialize,
    "execute": execute,
    "eval": evaluate,
    "import": import_value,
    "fetch": fetch,
    "call": call,
    "drop": drop,
    "shutdown": shutdown,
}


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
        except Exception as exc:  # noqa: BLE001
            print(json.dumps({"id": 0, "error": {"code": "E_PROTOCOL", "message": str(exc)}}), flush=True)
            continue
        rid = request.get("id", 0)
        try:
            handler = DISPATCH.get(request.get("method", ""))
            if handler is None:
                raise WorkerError("E_PROTOCOL", f"unknown method {request.get('method')!r}")
            print(json.dumps({"id": rid, "result": handler(request.get("params") or {})}), flush=True)
        except WorkerError as exc:
            print(json.dumps({"id": rid, "error": exc.obj()}), flush=True)
        except Exception as exc:  # noqa: BLE001
            print(json.dumps({"id": rid, "error": {"code": "InternalError", "message": f"{type(exc).__name__}: {exc}"}}), flush=True)


if __name__ == "__main__":
    main()
