#!/usr/bin/env python3
"""Prove the restored release tree is byte-identical to manifest.windows.json.

Task 5 Step 3 evidence. The handoff manifest stores the source project under
`.../share/project/<rel>`; `restored-project/<rel>` is the Windows copy of that
tree. This script walks every manifest entry in that subtree, resolves it into
restored-project, and checks SHA-256 plus byte size. It also walks
restored-project to catch any file that has no matching manifest entry.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

MARKER = "/share/project/"


def main() -> int:
    if len(sys.argv) != 3:
        print(
            "usage: verify_restored_project.py <manifest.windows.json> <restored-project>",
            file=sys.stderr,
        )
        return 2
    manifest_path = Path(sys.argv[1])
    restored = Path(sys.argv[2])
    if not manifest_path.is_file():
        print(f"manifest not found: {manifest_path}", file=sys.stderr)
        return 2
    if not restored.is_dir():
        print(f"restored-project not found: {restored}", file=sys.stderr)
        return 2

    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected: dict[str, tuple[str, int]] = {}
    for item in data["files"]:
        archive = item["archive_path"].replace("\\", "/")
        at = archive.find(MARKER)
        if at < 0:
            continue
        rel = archive[at + len(MARKER):]
        if rel:
            expected[rel] = (item["sha256"].lower(), int(item["bytes"]))

    failures: list[str] = []
    for rel, (want_sha, want_bytes) in sorted(expected.items()):
        target = restored / rel
        if not target.is_file():
            failures.append(f"MISSING {rel}")
            continue
        raw = target.read_bytes()
        got_sha = hashlib.sha256(raw).hexdigest()
        if got_sha != want_sha or len(raw) != want_bytes:
            failures.append(
                f"MISMATCH {rel} sha256={got_sha} bytes={len(raw)} "
                f"expected_sha256={want_sha} expected_bytes={want_bytes}"
            )

    on_disk = {
        p.relative_to(restored).as_posix()
        for p in restored.rglob("*")
        if p.is_file()
    }
    extras = sorted(on_disk - expected.keys())
    # Python bytecode caches are created at runtime by the tools themselves.
    # They are not release artifacts and were not present when the manifest
    # was generated, so report them separately instead of treating them as a
    # mutation of the signed tree.
    caches = [
        rel for rel in extras
        if "__pycache__/" in rel or rel.endswith(".pyc")
    ]
    unexpected = [rel for rel in extras if rel not in caches]
    for rel in unexpected:
        failures.append(f"UNEXPECTED {rel}")

    if failures:
        print(f"VERIFY FAILED: {len(failures)} problem(s)")
        for line in failures:
            print(line)
        return 1
    print(
        f"VERIFY OK: {len(expected)} restored-project file(s) matched "
        f"manifest.windows.json; 0 unexpected release file(s)"
    )
    if caches:
        print(f"NOTE: {len(caches)} transient Python bytecode cache(s) excluded:")
        for rel in caches:
            print(f"  {rel}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
