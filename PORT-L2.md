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
- Linux `python3 tools/t2_spike.py`: `t2 spike harness: 0 problem(s)`.
- Linux per-pack runners: all 25 promoted packs `rc=0`.
- Linux `check_runtime_evidence.py evidence/runtime-installs.md`: 0 problems.
- All 29 `signature.ed25519` files are unchanged from `origin/main`.
- Storage guards: Windows `C:` 57.67 GB free (>= 5.0); Linux `/mnt/data`
  1.7 GB free (>= 1.0).

The original spike evidence in `STATUS-L2-SPIKE.md` and
`evidence/l2-all-packs-report.md` describes the isolated dev-signed tree; its
signature counts do not apply to this port branch.
