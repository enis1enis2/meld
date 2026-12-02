# L2 port onto `main`

Branch: `spike-l2-port`, based on `origin/main` at `4935ece`.
Spike source: `C:\Users\Enis Polat\opencode-restored\meld\spike-l2` at `e6cf0d1`.

## Scope

This port brings the L2 implementation onto current main:

- all 28 `packs/*/pack.toml` files now declare `level = "L2"`;
- all promoted pack workers, codecs, runners, toolchain metadata, conformance
  fixtures, shared conformance runner, T2 harness, and evidence documents were
  copied from the spike;
- `install.ps1`, main's `.gitignore`, release scripts, release docs, trust
  roots, revocation lists, and all `signature.ed25519` files were preserved
  from main;
- the throwaway dev key, dev public key, dev trust root, dev revocations, and
  dev-only `tools/check_spike_tree.py` were not ported.

Release signatures are therefore **stale** for the promoted packs. This branch
is not release-safe until the release key holder re-signs the changed packs.
No tag, release, registry attestation, or remote release state was changed by
the port.

## Verification

Final remediation run (2026-11-30):

- Windows full discovery from Git Bash: `Ran 87 tests`, `OK (skipped=2)`.
  `cargo fmt`, workspace `clippy`/`test`, `doc`, and OCI-feature
  `clippy`/`test`: PASS. Shell-dependent tests need Git `usr/bin` on `PATH`.
- Windows Python gates: `fuzz_splitter.py`, `meld_check_ref.py`,
  `highlight_ref.py`, `check_grammar_sources.py`, `check_schemas.py`, and
  `smoke_manual_tools.py`: PASS.
- Windows pack verification: all 28 packs plus
  `tests/fixtures/pack-third-party`: PASS.
- Supply chain: `check_audit_expiry.py`, `cargo audit --deny warnings`,
  `cargo deny --all-features check`, and
  `generate_third_party_notices.py --check`: PASS.
- Markdownlint on every tracked Markdown file: 0 issues.
- Linux full verification from `/tmp/spike-l2-port`: `cargo fetch --locked`,
  Python discovery (`Ran 87 tests`, `OK (skipped=1)`), T2 harness
  (`0 problem(s)`), Rust `fmt`/`clippy`/`test`/`doc`, OCI-feature
  `clippy`/`test`, all packs, notices, and evidence: PASS. The remote harness
  supplies `MELD_PYDEPS` and a `/tmp/pydeps` symlink because those tests
  derive the dependency path from the workspace parent; CI installs
  `cryptography` into site-packages and needs neither.
- Linux per-pack runners: all 25 promoted packs `rc=0`.
- T3 recorded-digest test: PASS (rebuild step skipped because
  `wasm32-unknown-unknown` is not installed). The earlier digest failure was
  caused by the host's chrooted `cargo` wrapper losing the host `/tmp` path,
  not by repository code.
- All 29 `signature.ed25519` files are unchanged from `origin/main`.
- Storage guards: Windows `C:` >= 5.0 GB; Linux `/mnt/data` 5.9 GB free after
  removing the remote Cargo target directory (>= 1.0 GB).

## Follow-ups in this branch

- Worker and LSP external-process environments now forward `LOCALAPPDATA` on
  Windows so the Python install manager can locate its managed runtimes.
- The unsandboxed formatter failure path now captures child stderr and reports
  it instead of silently discarding it. A regression test covers the
  environment allowlist.
- The C/C++ workers use a MinGW-compatible line reader instead of `getline`.
  Their launchers expose native and POSIX paths: native paths for file I/O and
  POSIX paths for `sh -c`.
- Windows C/C++ worker execution uses `CreateProcessA` with redirected pipes
  instead of `cmd.exe`/`system()`, removing native/POSIX path-quoting failures.
- Bash marshal tests locate `python3`/`bash` in Git Bash installations instead
  of assuming POSIX-only resolution.
- The unused cfg-gated `worker_environment` import in `meld-cli` is fixed, and
  `curve25519-dalek` is pinned to `5.1.0` to clear `RUSTSEC-2026-0620`.
- The bash worker's arithmetic `eval` now uses a restricted Python AST evaluator
  instead of bash-only `$((code))`, which dash rejects on Ubuntu runners.
- The T2 spike harness keeps a 60-second read ceiling (cold Go worker builds on
  CI runners; the Go launcher caches its worker by source checksum) and now
  reports worker stderr on timeout; product worker limits are unchanged.
- The earlier Linux full-suite cryptography failures were environment-only.
  The suite passes with host Python plus glibc-compatible cryptography/cffi
  from the existing backup-side `pydeps` tree; no release trust material was
  changed.
- PR #16 review fixes: C/C++/Rust/Zig generated regions inject validated
  bindings; Go execute registers exports and `fetch` can read them; Go eval tags
  float output so integral floats remain JSON numbers; Go/Rust/Zig `call`
  dispatches known targets and returns structured errors for unknown targets;
  SQL statement splitting ignores semicolons in quotes/comments; TypeScript/TSX
  launchers use `--module node16 --moduleResolution node16`. Focused regression
  tests and affected pack checksums were updated.
- CI stabilization: the Go worker names its per-request binary `region.exe` on
  Windows and surfaces child launch errors instead of an empty message; the Go
  launcher caches its worker by source checksum (accepting the Windows `.exe`
  spelling) so several workers per run do not each pay a cold build; the C/C++
  import-binding assertions compare canonical JSON spacing; the T2 read ceiling
  absorbs cold Go builds. Verified through run 46719646171: Windows 1.90/stable
  green after the `.exe` fix; the macOS jobs were never scheduled (queued, then
  cancelled without steps).
- Second review pass: Java regions inject validated imported bindings, expose
  `EXPORTS`, preserve interior blank stdout lines, and encode JVM floats as JSON
  numbers; Scala eval does the same for `Double`/`Float`; TypeScript and TSX
  workers transpile region source through the TypeScript compiler API, run each
  region in a fresh `vm` context seeded from the persistent import namespace,
  and support JSX through a structural `React.createElement` shim; PHP, Ruby, R,
  Haskell, OCaml, and Dart reject unknown or missing `call` targets with
  structured errors instead of fabricating the fixture value. Java, TypeScript,
  TSX, and dynamic-language regression tests were added to
  `tools/tests/test_review_fixes.py`.


The original spike evidence in `STATUS-L2-SPIKE.md` and
`evidence/l2-all-packs-report.md` describes the isolated dev-signed tree; its
signature counts do not apply to this port branch. Promoted packs still need
release re-signing before release use.
