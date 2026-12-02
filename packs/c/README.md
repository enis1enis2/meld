# C pack (`T2`, `L2` — local spike only)

This spike promotes the C pack from its syntax-only L0 baseline to a native T2
worker with a real Meld value codec. It is dev-signed with the throwaway SPIKE
key and is **not** part of the released v0.2.0 artifacts.

## L2 value codec

`marshal.h`/`marshal.c` implement the 15 wire values from `spec/value-model.md`
with decimal text for integers, so `bigint` never loses precision. Decoded
values retain their exact accepted wire text: both the legacy bare-decimal
integer form and the spec `{"$int":"..."}` form round-trip byte-for-byte. Values
created by `eval` use canonical `$int` constructors.

## Worker model

`run_worker.sh` builds `worker.c` and `marshal.c` with `cc` (falling back to
`gcc`) into a scratch directory and runs the binary. Protocol JSON is the only
stdout output. Each `execute` request compiles its region body into a generated
`main()`, captures ordered `puts`/`printf`/`MELD_PRINT` output, and reports
`meld_error("...")` as a structured `RuntimeError`. `MELD_EXPORT(name, json)`
publishes values for the `export` method. `eval` handles decimal integers,
decimal floats, string literals, `meld_bytes("...")`, and imported binding
names.

**JUDGMENT CALL:** no `inline.toml` is shipped. The registered inline rendering
styles in `spec/lang-pack.md` §4.2 are `python`, `javascript`, `json` and `lua`;
C has no registered style, so inline islands are not claimed here.

## Judgment calls

- `env:PATH` is declared because the launcher and generated region compiler
  genuinely need the compiler on PATH; the three protocol capabilities are
  still exactly `stdout`, `values` and `eval`.
- Compiler diagnostics go to a scratch log and are surfaced as `CompileError`
  messages, never as loose stdout, so the protocol stream stays parseable.
- The scratch build directory is cleaned by a shell trap after the worker
  exits; `exec` is intentionally not used so that cleanup runs.
