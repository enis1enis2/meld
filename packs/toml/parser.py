"""Canonical TOML assignment parser/renderer for the toml pack."""
import json
import tomllib


def parse(text):
    docs = []
    for line in text.splitlines():
        if line.strip():
            docs.append(tomllib.loads(line))
    return docs


def _fmt(value):
    if isinstance(value, str):
        return json.dumps(value)
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    return json.dumps(value, separators=(",", ":"), sort_keys=True)


def render(values):
    lines = []
    for doc in values:
        for key, value in doc.items():
            lines.append(f"{key} = {_fmt(value)}")
    return lines
