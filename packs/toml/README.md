# toml pack (`T2`, `L2` — local spike only)

This pack promotes `toml` from syntax-only L0 to a genuine T2 worker with a
pack-owned Meld value codec and executable parser semantics. It is dev-signed
with the throwaway SPIKE key and is not part of the released v0.2.0 artifacts.

`parser.py` parses each source line as a `toml` document and renders a
canonical line per document. `eval` parses a document and selects an optional
`path` segment; imported wire is stored verbatim so both the legacy bare-decimal
integer form and the canonical `{"$int":"..."}` form round-trip exactly.
