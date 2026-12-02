#!/usr/bin/env python3
"""Validate the runtime installation evidence for the all-pack L2 pass."""
from __future__ import annotations

import re
import sys
from pathlib import Path

REQUIRED_RUNTIMES = frozenset(
    {
        "java",
        "javac",
        "rustc",
        "cargo",
        "dotnet",
        "deno",
        "go",
        "ruby",
        "php",
        "Rscript",
        "ghc",
        "dart",
        "ocaml",
        "scala",
        "zig",
        "solc",
        "python3",
        "node",
        "sqlite3",
    }
)

GUARDS = {"windows": 5.0, "linux": 1.0}
_FIELD = re.compile(r"^- ([a-z_]+): (.*)$")


def _parse(path: Path) -> tuple[dict[str, list[dict[str, str]]], list[str]]:
    records: dict[str, list[dict[str, str]]] = {}
    problems: list[str] = []
    current: str | None = None
    fields: dict[str, str] = {}

    def flush() -> None:
        nonlocal current, fields
        if current is None:
            return
        records.setdefault(current, []).append(fields)
        current = None
        fields = {}

    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            flush()
            current = line[3:].strip()
            continue
        match = _FIELD.match(line)
        if match and current is not None:
            fields[match.group(1)] = match.group(2).strip()
    flush()

    for runtime, entries in records.items():
        for entry in entries:
            host = entry.get("host", "")
            if host not in GUARDS:
                problems.append(f"{runtime}: unknown host {host!r}")
                continue
            try:
                after = float(entry.get("free_after_gb", ""))
            except ValueError:
                problems.append(f"{runtime}/{host}: invalid free_after_gb")
                continue
            if after < GUARDS[host]:
                problems.append(
                    f"{runtime}/{host}: free_after_gb {after} < {GUARDS[host]}"
                )
    return records, problems


def check_runtime_evidence(path: Path) -> int:
    records, problems = _parse(path)
    for runtime in sorted(REQUIRED_RUNTIMES):
        if runtime not in records:
            problems.append(f"{runtime}: no evidence record")
    for problem in problems:
        print(problem)
    print(f"runtime evidence: {len(problems)} problem(s)")
    return 1 if problems else 0


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: check_runtime_evidence.py <evidence.md>")
        return 2
    return check_runtime_evidence(Path(sys.argv[1]))


if __name__ == "__main__":
    raise SystemExit(main())
