# L2 review findings remediation design

Date: 2026-11-30
Branch: `spike-l2-port`
PR: #16

## Intent

PR #16 ports the all-pack L2 spike onto current `main`. CI is green, but eight
review threads remain unresolved. Two are stale (the bash arithmetic fix in
`a03deaf` and the TypeScript scratch-path fix in the autofix commits). The other
six identify real gaps between advertised L2 behavior and the generated-source
workers and pack utilities. This change closes those gaps without touching
release material or merging the PR.

## Goals

- Make imported bindings visible to generated C, C++, Rust, Zig, and Go regions.
- Retain exported values produced by Go regions and return them in `execute`.
- Preserve Go eval float type for integral-valued floats.
- Dispatch requested `call` targets in Go, Rust, and Zig, or reject unsupported
  targets with a structured protocol error instead of returning the hardcoded
  conformance value.
- Split SQL statements without breaking semicolons inside quoted literals or
  comments.
- Use a TypeScript compiler resolution mode supported by TypeScript 6 in both
  TypeScript and TSX launchers.
- Add focused regression coverage and refresh checksums for every touched pack.
- Resolve the two stale review threads after verifying the fixes are present.

## Non-goals

- No full typed value system in generated Rust/Zig/Go source. Bindings are
  injected as canonical wire strings; C/C++ keep their existing typed
  `MelValue` path.
- No new release signatures, trust roots, revocations, tags, releases, registry
  attestations, or remote release assets.
- No change to the central `packs/registry/index.json`; signatures remain
  intentionally stale until the release key holder re-signs promoted packs.
- No implementation of `export` for Rust/Zig beyond what the current findings
  require.
- No merge of PR #16.

## Anti-goals

- Silently accepting an unknown callable and fabricating a value.
- Treating semicolons inside SQL literals/comments as statement separators.
- Emitting generated source identifiers from unvalidated binding names.
- Massaging CI by weakening tests rather than fixing the workers.

## Constraints

- All 28 packs must continue to declare `level = "L2"`.
- Existing signatures are preserved byte-for-byte; pack checksums must be
  regenerated with `packtool.write_checksums` after source changes.
- Workers remain stdlib-only and must not install toolchains at runtime.
- Rust/Zig/Go generated programs run as separate processes, so bindings and
  exports must cross the process boundary through generated source or files.
- All CI checks currently pass at `a03deaf`; they must still pass after this
  change.
- Changes are added as new commits; `fcdd8cf`, `088bae1`, and subsequent
  commits are not amended.

## Approaches considered

1. **Targeted protocol-fidelity patch (chosen).** Modify each affected worker in
   place, add focused regression tests, regenerate affected checksums, and
   resolve stale threads. Moderate diff, preserves the current architecture.
2. **Test-first conformance expansion.** Add failing conformance cases for every
   finding first, then implement. Strongest evidence, but larger and slower;
   TypeScript 6 is not available locally to prove that path.
3. **Reject-only patch.** Reject unsupported imports/calls with structured
   errors. Smallest, but does not deliver the advertised L2 behavior and does
   not satisfy the review intent.

Approach 1 was chosen, with a small set of regression cases borrowed from
approach 2.

## Implementation decisions

### Generated C and C++ bindings

- `packs/c/worker.c` and `packs/cpp/worker.c` will emit a binding prelude before
  the user region body in `handle_execute`.
- Each validated binding name becomes a local `MelValue` initialized by the
  existing decoder from a safely escaped JSON string literal.
- Each generated binding is freed before `main` returns.
- `eval` continues to consult the worker-side binding table directly.

### Rust, Zig, and Go bindings

- `run_region`/`runRegion` will accept the worker binding map and prepend
  declarations to generated source.
- Imported names will be validated with the same identifier rules used by C;
  invalid names are rejected at `import` with `E_PROTOCOL`.
- Rust and Zig emit string constants containing canonical wire JSON. Go emits
  package-level string variables. This makes bindings usable for region-local
  fetch/export-style flows without requiring a JSON runtime in Rust or Zig.
- Complex typed conversion is explicitly deferred.

### Go exports

- Generated Go programs receive a `meld_export(name, wire)` helper that appends
  `name\twire\n` to a log file named by `MELD_EXPORT_LOG`.
- `execute` truncates the log before the run, parses it after success, returns
  the entries in `exports`, and registers each validated export in the worker
  binding table so `fetch({name:...})` can read it as the protocol requires.
- Export names are validated before emission and before registration.

### Go eval float type

- Generated eval programs print an explicit type tag (for example `f:` for
  floats and `v:` for other values) plus the formatted value.
- `evalValue` classifies by tag instead of checking for `.`, `e`, or `E` in
  formatted text. Integral floats remain JSON numbers.

### Go, Rust, and Zig calls

- `call` resolves `params.fn`, accepting either a plain string or a `{"$fn":...}`
  wrapper.
- A small registry seeds `produce` so the existing conformance case still
  returns `{"$int":"7"}`.
- Unknown or unsupported targets return a structured error such as
  `E_NOT_PROVIDED` with the requested name in the message. No target ever
  receives the fixture value by default.

### SQL splitting

- `packs/sql/parser.py` will use a quote/comment-aware scanner.
- The scanner splits only on semicolons outside single quotes, double quotes,
  backticks, bracketed identifiers, `--` line comments, and `/* */` block
  comments.
- Doubled quote escapes (`''`, `""`) are handled inside quoted regions.
- Existing `eval` behavior continues to use the first returned statement.

### TypeScript and TSX launchers

- Both launchers will use `--module node16 --moduleResolution node16`.
- The bare `--moduleResolution node` flag is removed.
- `node16` is supported by TypeScript 4.7 through TypeScript 6 and emits
  CommonJS in these scratch directories because no `package.json` sets ESM.

### Tests

- Add Python unit tests for the SQL splitter, including `SELECT 'a;b'`.
- Add static tests asserting the TypeScript/TSX launchers no longer use the
  deprecated resolution mode.
- Add focused worker tests that import a binding, run a generated region that
  references it, and verify the result; for Go also verify `execute.exports`
  and the follow-up `fetch`. Skip cleanly when a runtime is absent.
- Add a focused test that an unknown `call` target returns an error in Go,
  Rust, and Zig.
- Regenerate checksums for c, cpp, rust, zig, go, sql, typescript, and tsx.

### Review thread resolution

After the fix commits and CI are green, resolve thread IDs:

- Stale: `PRRT_kwDOV1T6N869RWNe` (bash arithmetic),
  `PRRT_kwDOV1T6N869RKDr` (TypeScript scratch path).
- Fixed by this change: `PRRT_kwDOV1T6N869S6z5` (C/C++/Rust/Zig bindings),
  `PRRT_kwDOV1T6N869S6z7` (SQL splitter),
  `PRRT_kwDOV1T6N869S1Dg` (Go bindings),
  `PRRT_kwDOV1T6N869S1Dj` (Go float),
  `PRRT_kwDOV1T6N869S1Dm` (Go/Rust/Zig call dispatch),
  `PRRT_kwDOV1T6N869RKDt` (TypeScript resolution mode).

## What is left to the builder

- Exact escaping helpers and generated source formatting, chosen to match the
  surrounding worker implementation.
- Whether to add tests to existing per-language test files or a shared generated
  worker test file; prefer the existing files when present.
- Commit grouping: one commit per coherent group is acceptable, but every commit
  must leave the branch buildable.
