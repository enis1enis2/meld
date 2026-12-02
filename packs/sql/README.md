# sql pack (`T2`, `L2` — local spike only)

This pack promotes `sql` from syntax-only L0 to a genuine T2 worker backed by
real in-memory SQLite. It is dev-signed with the throwaway SPIKE key and is not
part of the released v0.2.0 artifacts.

Each `region_id` owns one `sqlite3.Connection`, so DDL/DML and a later `SELECT`
share region state while different regions stay isolated. `execute` renders
returned rows as canonical wire JSON; `eval` returns the first row value;
`shutdown` closes every connection. Imported wire is stored verbatim so both
integer wire forms round-trip exactly.
