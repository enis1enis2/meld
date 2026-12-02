# markdown pack (`T2`, `L2` — local spike only)

This pack promotes `markdown` from syntax-only L0 to a genuine T2 worker with a
pack-owned Meld value codec and executable parser semantics. It is dev-signed
with the throwaway SPIKE key and is not part of the released v0.2.0 artifacts.

`parser.py` parses source lines into a nested Meld value model and renders them
back to canonical markdown text. `eval` returns the parsed value; imported wire is
stored verbatim so both integer wire forms round-trip exactly.
