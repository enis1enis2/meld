# csharp pack (`T2`, `L2` — local spike only)

C# is promoted to L2 in this dev-signed spike using mono mcs/mono 6.8.0.105.
`Worker.cs` owns a decimal-string Meld codec and compiles each region with `mcs`,
then runs it on mono, capturing real stdout and structured errors. Region code
must be a C# Main-body.
