"""Region-scoped SQLite execution for the sql pack."""
from __future__ import annotations

import json

from meld_marshal import encode


def statements(text: str) -> list[str]:
    return [part.strip() for part in text.split(";") if part.strip()]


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
