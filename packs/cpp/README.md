# C++ pack (`T2`, `L2` — local stretch spike)

This stretch pack applies the proven C L2 recipe to C++ using the same Meld
value codec and T2 worker source, compiled as C++17. It is dev-signed with the
throwaway SPIKE key and is **not** part of the released v0.2.0 artifacts.

## L2 value codec

`marshal.h`/`marshal.c` implement the 15 wire values from `spec/value-model.md`
with decimal text for integers. Decoded values retain their exact accepted wire
text, so both legacy bare-decimal ints and spec `{"$int":"..."}` ints round-trip
byte-for-byte. Worker-created values use canonical `$int` constructors.

## Worker model

`run_worker.sh` builds `worker.c` and `marshal.c` with `c++` (falling back to
`g++`) into a scratch directory. Protocol JSON is the only stdout output.
`execute` compiles each region as a generated C++17 `main()` and captures
ordered output; `meld_error("...")` is reported as a structured `RuntimeError`.
`eval` handles decimal integers, floats, string literals, `meld_bytes("...")`,
and imported binding names.

**JUDGMENT CALL:** no `inline.toml` is shipped. The registered inline rendering
styles in `spec/lang-pack.md` §4.2 are `python`, `javascript`, `json` and `lua`;
C++ has no registered style, so inline islands are not claimed here.
