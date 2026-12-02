# L2 conformance spike — status and evidence

Date: 2026-11-29
Tree: `C:\Users\Enis Polat\opencode-restored\meld\spike-l2` (Windows source of truth)
Linux test copy: `/tmp/spike-l2` on `6.18.59-haos-raspi aarch64` via
`ssh -i ~/.ssh/id_ed25519 -p 22222 root@192.168.1.12`
Design: `../DESIGN-L2-SPIKE.md` ·
`../docs/superpowers/specs/2026-11-29-l2-all-packs-design.md`
Plans: `../docs/superpowers/plans/2026-11-29-l2-conformance-spike.md` ·
`../docs/superpowers/plans/2026-11-29-l2-all-packs.md`
Full evidence: `evidence/l2-all-packs-report.md`

> **Port note (`spike-l2-port`):** this branch ports the spike source, pack
> manifests, and conformance fixtures onto `origin/main`. Release signature
> files, trust roots, and revocation lists are intentionally kept from main;
> the dev key and dev trust files were not ported. Signature counts below
> describe the isolated spike, not this branch. Re-signing with the release
> key is still required before any release use.

## 1. Executive summary

The original spike promoted `bash`, `c`, and `cpp`. This pass promoted the
remaining **22 non-L2 packs**: `typescript`, `tsx`, `json`, `toml`, `yaml`,
`css`, `html`, `markdown`, `sql`, `solidity`, `java`, `scala`, `csharp`, `rust`,
`go`, `zig`, `ruby`, `php`, `r`, `haskell`, `ocaml`, and `dart`.

The spike tree now has **25 promoted, dev-signed L2 packs** and **3 untouched,
release-signed reference packs** (`python`, `javascript`, `lua`). There are no
blocked packs and no fake `level` fields. Every promotion has a real worker,
codec, handshake, region/stdout behaviour, and conformance evidence.

Final gates:

- `t2 spike harness: 0 problem(s)`
- 25/25 pack conformance runners green
- 28/28 pack signatures verified under the expected trust root
- `check_spike_tree: OK`
- focused unittest suite: `Ran 21 tests ... OK`
- `VERIFY OK: 691 files matched manifest.windows.json`
- `VERIFY OK: 585 restored-project file(s) ... 0 unexpected release file(s)`

All of this is local spike evidence, not release evidence. It must be
reproduced in real Linux CI before any release decision.

## 2. Environment and caveats

- Windows is authoritative for source, dev signing, and release-invariant
  checks. Linux is authoritative for worker, codec, handshake, region, and
  conformance evidence.
- Linux runtimes live in the isolated chroot `/mnt/data/pkgmgr/debian-root`
  behind `/mnt/data/opencode/bin` wrappers that `cd` to the caller's `$PWD`.
  Scratch files are cwd-relative or under `/mnt/data`.
- `scp` is broken on the Linux host; sync uses a tar-over-SSH helper.
- The tree is LF-only, contains no `.ps1`, and uses only the throwaway dev key
  `448794edc820d9a5` for promoted packs. Untouched packs remain on release key
  `8ec9528bf1f0e31f`.
- Full Linux `unittest discover` still exits 1 because `cryptography` is absent
  and one nested-chroot T3 guest rebuild test fails. The focused suite is the
  authoritative test gate; signature verification is run on Windows.
- No release signing key, `GITHUB_TOKEN`, `HA_MCP_TOKEN`, tag, release, registry
  attestation, or remote state was used or changed.

## 3. Final commands and results

```text
local:  python tools/check_spike_tree.py
        -> check_spike_tree: OK
remote: python3 tools/check_spike_tree.py
        -> check_spike_tree: OK (packtool verify skipped: no cryptography)

remote: python3 -m unittest tools.tests.test_t2_spike \
            tools.tests.test_l2_conformance \
            tools.tests.test_check_runtime_evidence
        -> Ran 21 tests ... OK (exit 0)

remote: for each packs/*/tests/run_conformance.py
        -> 25 runners, 0 failures
remote: python3 tools/t2_spike.py
        -> t2 spike harness: 0 problem(s)
```

Harness detail: all 28 packs report `initialize ok (level=L2)`; all 25
promoted packs pass **legacy and spec** 15-value round-trips; `javascript` and
`lua` pass their native legacy form and `python` its native spec form.
The canonical 15 vectors and all per-pack conformance lines are in
`evidence/l2-all-packs-report.md`.

Signature split:

```text
25 promoted packs -> verified, key-id 448794edc820d9a5 (dev roots)
 3 untouched packs -> verified, key-id 8ec9528bf1f0e31f (release roots)
packs: 28; failures: 0
```

Release invariants:

```text
VERIFY OK: 691 files matched manifest.windows.json
VERIFY OK: 585 restored-project file(s) matched manifest.windows.json;
           0 unexpected release file(s)
```

Storage guards: Windows `C:` 58.89 → 58.32 GB (>= 5.0); Linux `/mnt/data`
1.57 → 1.7 GB (>= 1.0). Runtime and library versions are in
`evidence/runtime-installs.md` and the report.

## 4. Promotion paths

| group | packs | evidence path |
| --- | --- | --- |
| original spike | bash, c, cpp | shell line codec; compiled native `MelValue` codecs |
| TypeScript | typescript, tsx | tsc-compiled pack-owned workers |
| data | json, toml, yaml | py3l2 pack-owned Python codecs/parsers |
| docs | css, html, markdown | py3l2 pack-owned Python codecs/parsers |
| executable config | sql, solidity | SQLite region state; real `solc` compile |
| JVM/.NET | java, scala, csharp | Java/Scala JVM workers; mono `mcs` C# worker |
| native compilers | rust, go, zig | compiled region programs; exact wire preservation |
| scripting/functional | ruby, php, r, haskell, ocaml, dart | native JSON codecs and real language regions |

## 5. Explicit skips

- **Windows runtime installs:** `SKIP` (Chocolatey lock unavailable); Windows
  is not used for worker evidence.
- **Windows .NET SDK / Linux dotnet-sdk:** `SKIP`; `csharp` uses Linux mono
  `mcs` 6.8.0.105.
- **Full Linux unittest discovery:** `SKIP` as a promotion gate; two
  environment-only failures documented in the report.
- **Linux signature verification:** `SKIP` in-tree (`cryptography` absent);
  verification performed on Windows.
- **Blocked packs:** none.

## 6. Commit trail

`ff8a849` (original spike) · `59d898f` (runtimes) · `2ea28c7` (shared runner) ·
`b7b7f69` (TS/TSX) · `64c4035` (data) · `b148885` (docs) · `b14803f`
(SQL/Solidity) · `b7609ac` (JVM/C#) · `f35f05d` (Rust/Go/Zig) · `db449c8`
(scripting/functional) · final docs commit (this report and status).

## 7. Reproduction

1. Sync the Windows tree to `/tmp/spike-l2` on the Linux host.
2. Run `check_spike_tree.py`, the focused tests, all 25 pack conformance
   runners, and `tools/t2_spike.py`.
3. Verify the 28-pack signature matrix with the split trust roots.
4. Re-run both Windows release-invariant checks.
5. Reproduce on real Linux CI, then re-sign promoted packs with the release
   key only. Never carry the dev key or dev trust root into a release artifact.
