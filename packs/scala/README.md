# scala pack (`T2`, `L2` — local spike only)

Scala is promoted to L2 in this dev-signed spike. `Worker.scala` owns a
decimal-string Meld codec, compiles each region with Scala 2.11 `scalac`, and
runs the resulting class on `java` with `scala-library.jar`, capturing stdout
and structured compiler/runtime errors. Region code must be Scala statements.
