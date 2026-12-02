"""Real solc compiler bridge for the solidity pack."""
from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path

SOURCE_NAME = "Source.sol"


def compile_source(code: str) -> dict:
    """Compile Solidity with solc --combined-json abi,bin and map the output."""
    # The temp directory is relative to the worker cwd so the compiler sees the
    # same path view on every host.
    with tempfile.TemporaryDirectory(dir=".") as tmp:
        source = Path(tmp) / SOURCE_NAME
        source.write_text(code, encoding="utf-8")
        proc = subprocess.run(
            ["solc", "--combined-json", "abi,bin", SOURCE_NAME],
            cwd=tmp,
            capture_output=True,
            text=True,
        )
    if proc.returncode != 0:
        raise RuntimeError(f"solc failed: {proc.stderr.strip()}")
    raw = json.loads(proc.stdout)
    contracts = {}
    for full_name, body in raw.get("contracts", {}).items():
        name = full_name.split(":")[-1]
        abi = body["abi"]
        if isinstance(abi, str):
            abi = json.loads(abi)
        contracts[name] = {"abi": abi, "bin": body["bin"]}
    return {"version": raw.get("version"), "contracts": contracts}
