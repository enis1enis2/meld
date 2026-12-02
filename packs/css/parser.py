"""Canonical CSS rule parser/renderer for the css pack."""
import re

RULE = re.compile(r"^\s*([^{}]+)\{([^{}]*)\}\s*$")


def _scalar(text):
    if re.fullmatch(r"-?[0-9]+", text):
        return int(text)
    if re.fullmatch(r"-?[0-9]+\.[0-9]+", text):
        return float(text)
    return text


def parse(text):
    docs = []
    for line in text.splitlines():
        if not line.strip():
            continue
        match = RULE.match(line)
        if not match:
            raise ValueError(f"invalid css rule: {line!r}")
        declarations = {}
        for part in match.group(2).split(";"):
            if ":" not in part:
                continue
            key, value = part.split(":", 1)
            declarations[key.strip()] = _scalar(value.strip().strip('"'))
        docs.append({"selector": match.group(1).strip(), "declarations": declarations})
    return docs


def render(values):
    lines = []
    for doc in values:
        declarations = "; ".join(
            f"{key}: {value}" for key, value in doc["declarations"].items()
        )
        lines.append(f"{doc['selector']} {{ {declarations}; }}" if declarations
                     else f"{doc['selector']} {{ }}")
    return lines
