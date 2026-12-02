"""Region-scoped SQLite execution for the sql pack."""
from __future__ import annotations

import json

from meld_marshal import encode


def statements(text: str) -> list[str]:
    out: list[str] = []
    buf: list[str] = []
    i = 0
    length = len(text)
    in_single = False
    in_double = False
    in_backtick = False
    in_bracket = False
    in_line_comment = False
    in_block_comment = False

    while i < length:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < length else ""

        if in_line_comment:
            if ch == "\n":
                in_line_comment = False
                buf.append(ch)
            i += 1
            continue
        if in_block_comment:
            if ch == "*" and nxt == "/":
                in_block_comment = False
                i += 2
            else:
                i += 1
            continue
        if in_single:
            buf.append(ch)
            if ch == "'" and nxt == "'":
                buf.append(nxt)
                i += 2
            elif ch == "'":
                in_single = False
                i += 1
            else:
                i += 1
            continue
        if in_double:
            buf.append(ch)
            if ch == '"' and nxt == '"':
                buf.append(nxt)
                i += 2
            elif ch == '"':
                in_double = False
                i += 1
            else:
                i += 1
            continue
        if in_backtick:
            buf.append(ch)
            if ch == "`" and nxt == "`":
                buf.append(nxt)
                i += 2
            elif ch == "`":
                in_backtick = False
                i += 1
            else:
                i += 1
            continue
        if in_bracket:
            buf.append(ch)
            if ch == "]":
                in_bracket = False
            i += 1
            continue

        if ch == "-" and nxt == "-":
            # A line comment is whitespace up to its newline; the scanner keeps
            # that newline, so no extra separator is needed here.
            in_line_comment = True
            i += 2
            continue
        if ch == "/" and nxt == "*":
            # SQL treats a comment as whitespace. Preserve a separator so
            # `SELECT/* c */1` cannot collapse into the invalid `SELECT1`.
            if buf and not buf[-1].isspace():
                buf.append(" ")
            in_block_comment = True
            i += 2
            continue
        if ch == "'":
            in_single = True
            buf.append(ch)
            i += 1
            continue
        if ch == '"':
            in_double = True
            buf.append(ch)
            i += 1
            continue
        if ch == "`":
            in_backtick = True
            buf.append(ch)
            i += 1
            continue
        if ch == "[":
            in_bracket = True
            buf.append(ch)
            i += 1
            continue
        if ch == ";":
            part = "".join(buf).strip()
            if part:
                out.append(part)
            buf = []
            i += 1
            continue

        buf.append(ch)
        i += 1

    tail = "".join(buf).strip()
    if tail:
        out.append(tail)
    return out


def _columns(cursor) -> list[str]:
    return [description[0] for description in cursor.description]


def run_statements(connection, text: str) -> list[str]:
    """Execute each statement, rendering returned rows as canonical wire JSON."""
    lines: list[str] = []
    for statement in statements(text):
        cursor = connection.execute(statement)
        connection.commit()
        if cursor.description is None:
            continue
        columns = _columns(cursor)
        for row in cursor.fetchall():
            lines.append(canonical(encode(dict(zip(columns, row)))))
    return lines


def first_value(connection, text: str, path=None):
    """Evaluate a query by returning its first row's first (or named) value."""
    query = statements(text)[0]
    cursor = connection.execute(query)
    connection.commit()
    if cursor.description is None:
        return None
    row = cursor.fetchone()
    if row is None:
        return None
    columns = _columns(cursor)
    if path:
        key = str(path).strip("/")
        if key not in columns:
            raise KeyError(f"no column named {key!r}")
        return row[columns.index(key)]
    return row[0]


def canonical(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))
