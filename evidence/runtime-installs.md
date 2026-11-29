# Runtime install evidence — all-pack L2 pass

All installs happened on 2026-11-29 in the isolated Debian chroot
`/mnt/data/pkgmgr/debian-root` (wrapper prefix `/mnt/data/opencode/bin`).
Free space is recorded against `/mnt/data`; the guard is **>= 1.0 GB**. Windows
`C:` guard is **>= 5.0 GB**; Chocolatey could not acquire a lock, so no Windows
runtime installs were applied and Windows is not used for worker evidence.
Linux is authoritative for every worker and conformance result.

## java
- host: linux
- version: openjdk 17.0.21.1 2026-11-17
- source: apt openjdk-17-jdk-headless
- free_before_gb: 4.92
- free_after_gb: 4.66
- host: windows
- version: SKIP chocolatey lock unavailable (pre-existing Java 26 present)
- free_before_gb: 58.89
- free_after_gb: 58.89

## javac
- host: linux
- version: javac 17.0.21.1
- source: apt openjdk-17-jdk-headless
- free_before_gb: 4.92
- free_after_gb: 4.66
- host: windows
- version: SKIP chocolatey lock unavailable (pre-existing javac 26 present)
- free_before_gb: 58.89
- free_after_gb: 58.89

## rustc
- host: linux
- version: rustc 1.90.0 (cargo toolchain under /mnt/data/opencode/cargo)
- source: pre-existing isolated toolchain
- free_before_gb: 5.97
- free_after_gb: 5.97

## cargo
- host: linux
- version: cargo 1.90.0
- source: pre-existing isolated toolchain
- free_before_gb: 5.97
- free_after_gb: 5.97

## dotnet
- host: linux
- version: SKIP dotnet-sdk unavailable in Debian 12; C# uses mono mcs 6.8.0.105
- source: apt mono-mcs instead
- free_before_gb: 4.57
- free_after_gb: 4.52
- host: windows
- version: SKIP no SDK (runtimes 8.0.34/10.0.15 only)
- free_before_gb: 58.89
- free_after_gb: 58.89

## deno
- host: linux
- version: deno 2.8.2 (aarch64-unknown-linux-gnu)
- source: github.com/denoland/deno release
- free_before_gb: 3.23
- free_after_gb: 2.59
- host: windows
- version: deno 2.8.2 (pre-existing)
- free_before_gb: 58.89
- free_after_gb: 58.89

## go
- host: linux
- version: go version go1.19.8 linux/arm64
- source: apt golang-go
- free_before_gb: 5.82
- free_after_gb: 5.36
- host: windows
- version: SKIP chocolatey lock unavailable
- free_before_gb: 58.89
- free_after_gb: 58.89

## ruby
- host: linux
- version: ruby 3.1.2p20
- source: apt ruby-full
- free_before_gb: 5.94
- free_after_gb: 5.85
- host: windows
- version: SKIP chocolatey lock unavailable
- free_before_gb: 58.89
- free_after_gb: 58.89

## php
- host: linux
- version: PHP 8.2.36 (cli)
- source: apt php-cli
- free_before_gb: 5.85
- free_after_gb: 5.82
- host: windows
- version: SKIP chocolatey lock unavailable
- free_before_gb: 58.89
- free_after_gb: 58.89

## Rscript
- host: linux
- version: Rscript 4.2.2 Patched (2022-11-10 r83330)
- source: apt r-base-core
- free_before_gb: 4.63
- free_after_gb: 4.57
- host: windows
- version: SKIP chocolatey lock unavailable
- free_before_gb: 58.89
- free_after_gb: 58.89

## ghc
- host: linux
- version: ghc 9.0.2
- source: apt ghc
- free_before_gb: 4.52
- free_after_gb: 3.23
- host: windows
- version: SKIP chocolatey lock unavailable
- free_before_gb: 58.89
- free_after_gb: 58.89

## dart
- host: linux
- version: Dart SDK 3.14.1 (linux_arm64)
- source: storage.googleapis.com/dart-archive stable SDK
- free_before_gb: 3.12
- free_after_gb: 1.57
- host: windows
- version: SKIP chocolatey lock unavailable
- free_before_gb: 58.89
- free_after_gb: 58.89

## ocaml
- host: linux
- version: ocaml 4.13.1 / ocamlc 4.13.1
- source: apt ocaml-nox
- free_before_gb: 5.36
- free_after_gb: 4.92
- host: windows
- version: SKIP chocolatey lock unavailable
- free_before_gb: 58.89
- free_after_gb: 58.89

## scala
- host: linux
- version: scala 2.11.12 (LD_LIBRARY_PATH pinned to java-17)
- source: apt scala
- free_before_gb: 4.66
- free_after_gb: 4.63
- host: windows
- version: SKIP chocolatey lock unavailable
- free_before_gb: 58.89
- free_after_gb: 58.89

## zig
- host: linux
- version: zig 0.14.1
- source: ziglang.org aarch64-linux tarball
- free_before_gb: 3.19
- free_after_gb: 2.27
- host: windows
- version: SKIP chocolatey lock unavailable
- free_before_gb: 58.89
- free_after_gb: 58.89

## solc
- host: linux
- version: solc 0.8.39+commit.ce47f2c8 (static linux arm)
- source: github.com/argotorg/solidity release
- free_before_gb: 3.15
- free_after_gb: 3.12
- host: windows
- version: solc 0.8.39 via npm global (pre-existing)
- free_before_gb: 58.89
- free_after_gb: 58.33

## python3
- host: linux
- version: Python 3.11.2 (PyYAML 6.0, markdown 3.4.1)
- source: pre-existing plus apt python3-pip/python3-yaml/python3-markdown
- free_before_gb: 5.97
- free_after_gb: 5.94

## node
- host: linux
- version: v18.20.4
- source: pre-existing isolated wrapper
- free_before_gb: 5.97
- free_after_gb: 5.97

## sqlite3
- host: linux
- version: 3.50.4
- source: pre-existing
- free_before_gb: 5.97
- free_after_gb: 5.97

## Addendum — final L2 pass completion (2026-11-29)

The original records above are the install-time readings. This addendum records
the later toolchain/library details and permission fix needed by the final
scripting/functional packs, plus the closing guard readings.

- host: linux
- component: mono-mcs
- version: Mono C# compiler 6.8.0.105 (mono JIT 6.8.0.105)
- source: apt mono-mcs; used in place of dotnet-sdk for the `csharp` L2 worker
- evidence: `mcs --version`, `mono --version`
- free_after_gb: 4.52

- host: linux
- component: scala/scalac
- version: Scala compiler 2.11.12, Java 17 runtime with pinned scala-library.jar
- source: apt scala
- evidence: `scalac -version`
- free_after_gb: 4.63

- host: linux
- component: solc (direct static binary)
- version: 0.8.39+commit.ce47f2c8.Linux.g++
- source: github.com/argotorg/solidity release, static linux arm binary
- evidence: `solc --version` through the isolated wrapper; bytecode metadata hash
  `239b512b772cbef9a29d7c6dea76e399dc542aa6f5b9350576c1198518af3eb36`
- free_after_gb: 3.12

- host: linux
- component: rustc/cargo
- version: rustc 1.90.0 (1159e78c4 2025-09-14), cargo 1.90.0 (840b83a10 2025-07-30)
- source: pre-existing isolated toolchain under `/mnt/data/opencode/cargo`
- evidence: `rustc --version`, `cargo --version`
- free_after_gb: 5.97

- host: linux
- component: R jsonlite
- version: 1.8.4+dfsg-1
- source: apt r-cran-jsonlite (alongside Rscript 4.2.2)
- evidence: `dpkg-query -W r-cran-jsonlite`
- free_after_gb: 4.57

- host: linux
- component: Haskell aeson
- version: aeson 2.0.3.0 (GHC 9.0.2)
- source: apt libghc-aeson-dev
- evidence: `ghc-pkg field aeson version`
- free_after_gb: 3.23

- host: linux
- component: OCaml yojson
- version: yojson 2.0.2-2 (OCaml 4.13.1)
- source: apt libyojson-ocaml-dev
- evidence: `dpkg-query -W libyojson-ocaml-dev`; worker links
  `/usr/lib/ocaml/yojson/yojson.cma`
- free_after_gb: 4.92

- host: linux
- component: Dart runtime permissions (no new download)
- version: Dart SDK 3.14.1 (stable), linux_arm64
- source: chmod 755 on `dartvm`, `dartaotruntime`, and `dartcliruntime` in the
  already-installed SDK; `dart:convert` supplies the JSON codec
- evidence: `dart --version`; real script execution and JSON encode/decode probes
  changed from rc 255 to rc 0
- free_after_gb: 1.57

## Closing storage guards

- host: linux
- path: /mnt/data
- free_before_gb: 1.57
- free_after_gb: 1.7
- guard: >= 1.0 GB — PASS

- host: windows
- path: C:
- free_before_gb: 58.89
- free_after_gb: 58.32
- guard: >= 5.0 GB — PASS
