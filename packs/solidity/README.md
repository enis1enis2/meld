# solidity pack (`T2`, `L2` — local spike only)

This pack promotes `solidity` from syntax-only L0 to a genuine T2 worker that
calls the real `solc --combined-json abi,bin` compiler. It is dev-signed with the
throwaway SPIKE key and is not part of the released v0.2.0 artifacts.

`parser.py` writes each region's source to a relative `Source.sol` temp file,
runs `solc`, and maps contracts to their ABI and bytecode. `execute` emits
canonical compiler JSON; `eval` returns the encoded ABI/bytecode map. Compiler
errors surface as structured `RuntimeError` replies.
