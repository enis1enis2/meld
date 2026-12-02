# tsx pack (`T2`, `L2` — local spike only)

This pack promotes `tsx` from its syntax-only L0 baseline to a genuine T2
worker. It is dev-signed with the throwaway SPIKE key and is **not** part of the
released v0.2.0 artifacts.

## L2 value codec

`marshal.ts` is a TypeScript port of the JavaScript Meld value codec. Incoming
integer wire text is preserved exactly: both legacy bare-decimal strings and
canonical `{"$int":"..."}` wrappers round-trip. Values created by this worker
(for example the `produce` binding) use the canonical `$int` constructor.

## Worker model

`run_worker.sh` compiles `marshal.ts` and `worker.tsx` with `tsc` (--jsx react)
into a scratch directory and runs the compiled worker with `node`. The worker
implements initialize, execute, eval, import, fetch, call, drop and shutdown
over the JSON-line T2 protocol.

**JUDGMENT CALL:** the worker source uses TypeScript typing but no JSX element,
so the TSX launcher proves the TSX compilation path without adding a React
runtime dependency to the spike tree.
