#!/usr/bin/env python3
"""Regression tests for SQL statement splitting."""
from __future__ import annotations

import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "packs" / "sql"))

import parser  # noqa: E402


class SqlParserTests(unittest.TestCase):
    def test_split_ignores_semicolons_inside_single_quotes(self):
        text = "INSERT INTO t VALUES ('a;b'); SELECT 'x;y' AS s"
        self.assertEqual(
            parser.statements(text),
            ["INSERT INTO t VALUES ('a;b')", "SELECT 'x;y' AS s"],
        )

    def test_split_ignores_semicolons_in_comments_and_identifiers(self):
        text = (
            "CREATE TABLE [semi;colon] (value TEXT); "
            "-- keep ; in comment\n"
            "INSERT INTO [semi;colon] VALUES ('ok'); "
            "/* block ; comment */ SELECT value FROM [semi;colon]"
        )
        self.assertEqual(
            parser.statements(text),
            [
                "CREATE TABLE [semi;colon] (value TEXT)",
                "INSERT INTO [semi;colon] VALUES ('ok')",
                "SELECT value FROM [semi;colon]",
            ],
        )


if __name__ == "__main__":
    unittest.main()
