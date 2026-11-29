# Bash pack (`T2`, `L2` — local spike only)

Bash is the first executable language added in the 2026-11-20 expansion batch.
It reuses the protocol worker proven by the third-party `shell` fixture
(`tests/fixtures/pack-third-party`) but pins a real published grammar and is a
strict built-in pack.

## L2 value bridge (spike)

The spike worker adds `import`, `fetch`, `export` and `eval` on top of the
original `initialize`/`execute`/`shutdown` methods and reports
`level = "L2"` with `values` and `eval` caps. All 15 canonical Meld vectors
round-trip exactly through the binding table.

**JUDGMENT CALL:** shell variables are strings. `marshal.sh` maps scalar values
to plain shell strings and keeps tagged/structured values as canonical JSON
text. A scalar string that itself looks like JSON is ambiguous in the shell
model; the binding table preserves the original wire form so `fetch` is exact.
This is a local, dev-signed spike pack — it is not part of the released v0.2.0
artifacts.

No `inline.toml` is shipped: the inline rendering styles in
`spec/lang-pack.md` §4.2 are `python`, `javascript`, `json` and `lua`; shell has
no registered rendering style, so inline islands are not claimed here.

## Judgment calls

- The POSIX `sh` worker is invoked with `sh`, not `bash`, so the pack also
  serves the `sh`/`shell`/`posix-sh` aliases. Bash-only syntax is still parsed
  by the pinned tree-sitter grammar; execution follows the declared aliases.
- JSON/base64 protocol lines are encoded with the Python 3 standard library
  inside `worker.sh`. Python 3 is already required by the Meld tooling; the
  executed region itself still runs in `sh -c`.
- Arithmetic `eval` uses a restricted Python AST evaluator rather than
  `sh` arithmetic expansion: dash rejects `code="20 + 22"; $((code))` where
  bash accepts it, and the pack must behave the same on both shells.
- `region_end.wat` is a reference-only WAT stub returning `-1`, so Meld uses
  the deterministic raw-hash delimiter fallback. Source examples therefore use
  `@bash#"..." "#` blocks rather than relying on brace balancing.
- No `formatter.toml` is shipped. `meld fmt` keeps the region body verbatim
  instead of guessing a formatter (spec/lang-pack.md §4.4).
