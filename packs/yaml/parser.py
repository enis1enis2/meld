"""Canonical YAML scalar/document parser/renderer for the yaml pack."""
import json
import yaml


def parse(text):
    docs = []
    for line in text.splitlines():
        if line.strip():
            docs.append(yaml.safe_load(line))
    return docs


def render(values):
    lines = []
    for value in values:
        if isinstance(value, str):
            lines.append(value)
        elif isinstance(value, bool):
            lines.append("true" if value else "false")
        elif value is None:
            lines.append("null")
        elif isinstance(value, (int, float)):
            lines.append(str(value))
        else:
            lines.append(json.dumps(value, separators=(",", ":"), sort_keys=True))
    return lines
