# All-pack L2 spike — final evidence report

Date: 2026-11-29
Tree: `C:\Users\Enis Polat\opencode-restored\meld\spike-l2` (Windows source of truth)
Linux test copy: `/tmp/spike-l2` on `6.18.59-haos-raspi aarch64`, reached with
`ssh -i ~/.ssh/id_ed25519 -p 22222 root@192.168.1.12`
Design: `../DESIGN-L2-SPIKE.md` and `../docs/superpowers/specs/2026-11-29-l2-all-packs-design.md`
Plan: `../docs/superpowers/plans/2026-11-29-l2-conformance-spike.md` and
`../docs/superpowers/plans/2026-11-29-l2-all-packs.md`

> **Port note (`spike-l2-port`):** this branch ports the spike source, pack
> manifests, and conformance fixtures onto `origin/main`. Release signature
> files, trust roots, and revocation lists are intentionally kept from main;
> the dev key and dev trust files were not ported. Signature counts below
> describe the isolated spike, not this branch. Re-signing with the release
> key is still required before any release use.

## 1. Outcome

All 22 packs that were still non-L2 at the start of this pass are now genuine
L2 packs in the isolated dev-signed tree. Together with the original spike's
`bash`, `c`, and `cpp`, that is **25 promoted, dev-signed packs**; only the
three reference packs `python`, `javascript`, and `lua` remain untouched and
release-signed. There are **no blocked packs** and no fake `level` fields.

Every promotion has all four required pieces of evidence:

1. a real pack-owned T2 worker launched by the pack's own `run_worker.sh`;
2. a real codec that preserves imported wire text exactly and emits canonical
   `{"$int":"..."}` for values it creates;
3. a real handshake reporting `level = "L2"` with `values`, `stdout`, and `eval`
   caps; and
4. a pack-owned `tests/conformance.json` replayed by
   `tools/l2_conformance.py`, plus both legacy and spec vector forms in the
   shared harness.

Final gates: `t2 spike harness: 0 problem(s)`, 25/25 pack conformance runners
green, 28/28 pack signatures verified under the expected trust root, and both
release-invariant checks green.

## 2. Runtime and library versions

Observed in the isolated Debian chroot `/mnt/data/pkgmgr/debian-root`; Windows
is used only for installs, dev signing, and release-invariant checks.

| component | version | role |
| --- | --- | --- |
| sh | POSIX shell via SSH wrapper | `bash` launcher/region |
| python3 | 3.11.2 (PyYAML 6.0, markdown 3.4.1) | reference worker; data/doc codecs |
| node | 18.20.4 | `javascript`, `tsx` launcher |
| deno | 2.8.2 | TypeScript/TSX compile stage |
| lua | 5.4.4 | reference worker |
| ruby | 3.1.2p20 | `ruby` worker and regions |
| php | 8.2.36 CLI | `php` worker and regions |
| R / Rscript | 4.2.2 Patched, jsonlite 1.8.4 | `r` worker/codec |
| ghc / runghc | 9.0.2, aeson 2.0.3.0 | `haskell` worker/codec/regions |
| ocaml / ocamlc | 4.13.1, yojson 2.0.2 | `ocaml` worker/codec/regions |
| dart | SDK 3.14.1 stable, `dart:convert` | `dart` worker/codec/regions |
| java / javac | OpenJDK 17.0.21.1 | `java`, `scala` runtime |
| scala / scalac | 2.11.12 | `scala` worker/regions |
| mono / mcs | 6.8.0.105 | `csharp` worker/regions |
| rustc / cargo | 1.90.0 | `rust` worker/regions |
| go | 1.19.8 | `go` worker/regions |
| zig | 0.14.1 | `zig` worker/regions |
| solc | 0.8.39+commit.ce47f2c8.Linux.g++ | `solidity` compile evidence |
| sqlite3 | 3.50.4 | region-scoped `sql` state |

Dart needed one post-install permission repair: `dartvm`, `dartaotruntime`,
and `dartaotruntime`/`dartcliruntime` were `0644`; `chmod 755` on those SDK
binaries changed real script execution from silent `rc 255` to `rc 0`. No new
Dart download was performed.

## 3. Commands and exact results

### 3.1 Tree and tests

```text
check_spike_tree.py (Windows)        -> check_spike_tree: OK
check_spike_tree.py (Linux)          -> check_spike_tree: OK (packtool verify skipped: no cryptography)
python3 -m unittest tools.tests.test_t2_spike \
    tools.tests.test_l2_conformance \
    tools.tests.test_check_runtime_evidence
                                     -> Ran 21 tests ... OK (exit 0)
python3 tools/t2_spike.py            -> t2 spike harness: 0 problem(s)
check_runtime_evidence.py evidence/runtime-installs.md
                                     -> runtime evidence: 0 problem(s)
```

Full discovery was also run and is **not** used as a promotion gate on this
host:

```text
python3 -m unittest discover -s tools/tests -v
  -> Ran 76 tests, FAILED (failures=1, errors=1, skipped=2)
```

The two environment-only problems are:
- `test_packtool ... ERROR: ModuleNotFoundError: No module named 'cryptography'`
  on Linux (signature verification is therefore run on Windows instead).
- `test_recorded_digest_matches_committed_component ... AssertionError: T3
  guest rebuild failed` in the nested chroot/test-temp path.

No promoted pack relied on those two tests. The focused suite, pack
conformance, and harness all pass.

### 3.2 Per-pack conformance

Run on Linux as `python3 packs/<lang>/tests/run_conformance.py` with a 300 s
per-pack bound. `rc=0` means the runner completed with no failure; `bash`, `c`,
and `cpp` from the original spike do not print a summary line, so their case
counts are shown instead.

| pack | result |
| --- | --- |
| bash | rc=0, 21 `ok` cases, 0 `FAIL` |
| c | rc=0, 23 `ok` cases, 0 `FAIL` |
| cpp | rc=0, 23 `ok` cases, 0 `FAIL` |
| csharp | `csharp conformance: 0 failure(s)` |
| css | `css conformance: 0 failure(s)` |
| dart | `dart conformance: 0 failure(s)` |
| go | `go conformance: 0 failure(s)` |
| haskell | `haskell conformance: 0 failure(s)` |
| html | `html conformance: 0 failure(s)` |
| java | `java conformance: 0 failure(s)` |
| json | `json conformance: 0 failure(s)` |
| markdown | `markdown conformance: 0 failure(s)` |
| ocaml | `ocaml conformance: 0 failure(s)` |
| php | `php conformance: 0 failure(s)` |
| r | `r conformance: 0 failure(s)` |
| ruby | `ruby conformance: 0 failure(s)` |
| rust | `rust conformance: 0 failure(s)` |
| scala | `scala conformance: 0 failure(s)` |
| solidity | `solidity conformance: 0 failure(s)` |
| sql | `sql conformance: 0 failure(s)` |
| toml | `toml conformance: 0 failure(s)` |
| tsx | `tsx conformance: 0 failure(s)` |
| typescript | `typescript conformance: 0 failure(s)` |
| yaml | `yaml conformance: 0 failure(s)` |
| zig | `zig conformance: 0 failure(s)` |

`python`, `javascript`, and `lua` were already-L2 reference packs with no
pack-owned conformance fixture in this spike; they are covered by the shared
harness below.

### 3.3 Handshake, region, and vector matrix

The harness reports `initialize ok (level=L2)` for all 28 packs, real `stdout`
and structured-error cases for every worker, and these round-trip results:

- All 25 promoted packs: **legacy round-trip ok (15 values)** and **spec
  round-trip ok (15 values)**.
- Reference packs: `javascript` and `lua` legacy only, `python` spec only —
  matching the wire form those shipped packs actually emit.

The canonical vector set is unchanged:

| # | name | legacy wire | spec wire |
| --- | --- | --- | --- |
| 1 | null | `null` | `null` |
| 2 | bool | `true` | `true` |
| 3 | int | `"42"` | `{"$int":"42"}` |
| 4 | bigint | `"123456789012345678901234567890"` | `{"$int":"123456789012345678901234567890"}` |
| 5 | float | `1.5` | `1.5` |
| 6 | string | `"hello"` | `"hello"` |
| 7 | bytes | `{"$bytes":"AP7+"}` | `{"$bytes":"AP7+"}` |
| 8 | list | `["1","2","3"]` | `["1","2","3"]` |
| 9 | map | `{"$map":{"a":"7","b":"hello"}}` | same |
| 10 | variant | `{"$variant":{"case":"some","value":"1"}}` | same |
| 11 | option | `{"$some":"5"}` | same |
| 12 | ok | `{"$ok":"6"}` | same |
| 13 | err | `{"$err":"bad"}` | same |
| 14 | handle | `{"$handle":{"id":"h1","resource":"Db","borrow":true}}` | same |
| 15 | fn | `{"$fn":"r0:produce"}` | same |

Spike codecs keep the exact accepted wire text and return it unchanged;
created integers use canonical `{"$int":"..."}`. No vector was normalized to
make a test pass.

### 3.4 Signature matrix

Verification used `packtool.verify_pack(..., require_trusted=True)` on Windows,
with dev roots for promoted packs and release roots for untouched packs.

| group         | packs                                                                                                                                                       | key-id             | result      |
| ------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------ | ----------- |
| promoted (25) | bash, c, cpp, typescript, tsx, json, toml, yaml, css, html, markdown, sql, solidity, java, scala, csharp, rust, go, zig, ruby, php, r, haskell, ocaml, dart | `448794edc820d9a5` | 25 verified |
| untouched (3) | python, javascript, lua                                                                                                                                     | `8ec9528bf1f0e31f` | 3 verified  |

Total: `packs: 28; failures: 0`. Checksum entry counts: promoted packs 14–19
files each; untouched packs 14–15 files each.

### 3.5 Release invariants

```text
powershell -ExecutionPolicy Bypass -File opencode-handoff-windows\verify.ps1
  -> VERIFY OK: 691 files matched manifest.windows.json

python spike-l2\tools\verify_restored_project.py \
    opencode-handoff-windows\manifest.windows.json \
    opencode-restored\meld\restored-project
  -> VERIFY OK: 585 restored-project file(s) matched manifest.windows.json;
     0 unexpected release file(s)
     NOTE: 14 transient Python bytecode cache(s) excluded
```

`git -C spike-l2 status --short` was clean after the Task 9 commit; after this
report commit it contains only `STATUS-L2-SPIKE.md` and this report under
`spike-l2`. No release artifact under `opencode-handoff-windows/` or
`restored-project/` was modified.

### 3.6 Storage guards

| host | path | before | after | guard | result |
| --- | --- | --- | --- | --- | --- |
| Windows | `C:` | 58.89 GB | 58.32 GB | >= 5.0 GB | PASS |
| Linux | `/mnt/data` | 1.57 GB | 1.7 GB | >= 1.0 GB | PASS |

Historical install-time readings are in `evidence/runtime-installs.md`, with a
closing addendum for the later library/permission details.

## 4. Explicit skips and limits

- **Blocked packs:** none. Every pack that was non-L2 at baseline is L2 in the
  spike tree.
- **Windows runtime installs:** `SKIP` — Chocolatey lock unavailable. Windows
  is not used for worker/conformance evidence.
- **Windows `.NET`:** `SKIP` — only runtime 8.0.34/10.0.15 present; `csharp`
  uses mono `mcs` 6.8.0.105 on Linux.
- **Linux `dotnet-sdk`:** `SKIP` — unavailable in Debian 12; mono used instead.
- **Full Linux unittest discovery:** two environment problems documented in
  §3.1; focused suite is authoritative.
- **Linux signature verification:** `SKIP` in-tree because `cryptography` is
  absent; signature matrix was run on Windows.
- No release signing key, `GITHUB_TOKEN`, `HA_MCP_TOKEN`, tag, release,
  registry attestation, or remote state was used or changed.

## 5. Promotion paths

| pack | real runtime / codec | promotion path |
| --- | --- | --- |
| bash | `sh` + python3 line codec | original spike |
| c, cpp | compiled native C/C++ `MelValue` codec | original spike |
| typescript, tsx | tsc-compiled pack-owned TS workers | Task 3 |
| json, toml, yaml | py3l2 pack-owned Python codec + parser | Task 4 |
| css, html, markdown | py3l2 pack-owned Python codec + parser | Task 5 |
| sql | region-scoped SQLite via sqlite3 | Task 6 |
| solidity | `solc --combined-json abi,bin` | Task 6 |
| java, scala, csharp | JVM/mono workers with native value codecs | Task 7 |
| rust, go, zig | compiled region programs; exact wire preservation | Task 8 |
| ruby, php, r | compact dynamic-language JSON codecs | Task 9 |
| haskell, ocaml, dart | Aeson / Yojson / `dart:convert` native values | Task 9 |

## 6. Commit trail

- `ff8a849` — original `bash`, `c`, `cpp` L2 evidence and verifier
- `59d898f` — runtime installs with storage guards
- `2ea28c7` — shared conformance runner
- `b7b7f69` — `typescript`, `tsx`
- `64c4035` — `json`, `toml`, `yaml`
- `b148885` — `css`, `html`, `markdown`
- `b14803f` — `sql`, `solidity`
- `b7609ac` — `java`, `scala`, `csharp`
- `f35f05d` — `rust`, `go`, `zig`
- `db449c8` — `ruby`, `php`, `r`, `haskell`, `ocaml`, `dart`

This report and the updated status file are the final docs commit.

## 7. Reproduction checklist

1. Use the Windows tree as source of truth; sync to `/tmp/spike-l2` on the
   Linux host. Keep the tree LF-only with no `.ps1`.
2. Run `tools/check_spike_tree.py`, the focused unittest set, all 25
   `packs/*/tests/run_conformance.py`, and `tools/t2_spike.py`.
3. Verify signatures with the split trust roots shown in §3.4.
4. Re-run the two Windows release-invariant checks before any release work.
5. In real CI, re-sign promoted packs with the release key only after
   reproducing this evidence there. Do not carry the dev key or dev trust root
   into a release artifact.
