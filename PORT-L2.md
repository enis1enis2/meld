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

- Windows focused suite: `python -m unittest tools.tests.test_t2_spike
  tools.tests.test_l2_conformance tools.tests.test_check_runtime_evidence`
  -> 21 tests, OK.
- Linux focused suite from `/tmp/spike-l2-port`: 21 tests, OK.
- Linux full discovery with the real cargo toolchain and host-compatible
  Python crypto dependencies: `Ran 87 tests`, `OK (skipped=1)`.
- Linux `python3 tools/t2_spike.py`: `t2 spike harness: 0 problem(s)`.
- Linux per-pack runners: all 25 promoted packs `rc=0`.
- Gates `fuzz_splitter.py`, `meld_check_ref.py`, `highlight_ref.py`,
  `check_grammar_sources.py`, and `check_schemas.py`: PASS.
- Linux `check_runtime_evidence.py evidence/runtime-installs.md`: 0 problems.
- T3 recorded-digest test: PASS (rebuild step skipped because
  `wasm32-unknown-unknown` is not installed). The earlier digest failure was
  caused by the host's chrooted `cargo` wrapper losing the host `/tmp` path,
  not by repository code.
- Rust: `cargo fmt --all -- --check`, `cargo test --workspace --all-targets
  --locked`, `cargo clippy --workspace --all-targets --locked -- -D warnings`,
  `cargo doc --workspace --no-deps --locked`, and
  `cargo clippy -p meld-sandbox --features oci --all-targets --locked -- -D
  warnings`: PASS. Windows shell-dependent tests need Git `usr/bin` on `PATH`.
- `python tools/generate_third_party_notices.py --check`: PASS.
- Markdownlint on the three changed Markdown documents: 0 issues.
- All 29 `signature.ed25519` files are unchanged from `origin/main`.
- Storage guards: Windows `C:` >= 5.0 GB; Linux `/mnt/data` 1.7 GB free before
  cleanup and 5.9 GB free after freeing remote space (>= 1.0 GB). Remote
  `/tmp` has 6.3 MB free after cleanup.

## Follow-ups in this branch

- Worker and LSP external-process environments now forward `LOCALAPPDATA` on
  Windows so the Python install manager can locate its managed runtimes.
- The unsandboxed formatter failure path now captures child stderr and reports
  it instead of silently discarding it. A regression test covers the
  environment allowlist.
- The earlier Linux full-suite cryptography failures were environment-only.
  The suite passes with host Python plus glibc-compatible cryptography/cffi
  from the existing backup-side `pydeps` tree; no release trust material was
  changed.

The original spike evidence in `STATUS-L2-SPIKE.md` and
`evidence/l2-all-packs-report.md` describes the isolated dev-signed tree; its
signature counts do not apply to this port branch. Promoted packs still need
release re-signing before release use.
