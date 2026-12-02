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


    def test_block_comment_preserves_token_boundaries(self):
        # A comment is whitespace; removing it must not merge tokens.
        self.assertEqual(
            parser.statements("SELECT/* comment */1; /* lead */ SELECT 2/* gap */+3"),
            ["SELECT 1", "SELECT 2 +3"],
        )

    def test_line_comment_preserves_token_boundaries(self):
        self.assertEqual(
            parser.statements("SELECT-- comment\n1; SELECT 2-- gap\n+3"),
            ["SELECT\n1", "SELECT 2\n+3"],
        )


if __name__ == "__main__":
    unittest.main()
