"""Canonical JSON document parser/renderer for the json pack."""
import json


def parse(text):
    docs = []
    for line in text.splitlines():
        if line.strip():
            docs.append(json.loads(line))
    return docs


def render(values):
    lines = []
    for value in values:
        if isinstance(value, str):
            lines.append(value)
        else:
            lines.append(json.dumps(value, separators=(",", ":"), sort_keys=True))
    return lines
