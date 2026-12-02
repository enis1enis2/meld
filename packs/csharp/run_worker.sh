#!/bin/sh
# Compile the C# worker with mono mcs, then run it on the mono runtime.
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
if [ -d /mnt/data ]; then tmp_base=/mnt/data; else tmp_base=${TMPDIR:-/tmp}; fi
tmpdir=$(mktemp -d "$tmp_base/meld-csharp-worker.XXXXXX")
trap 'rm -rf "$tmpdir"' 0 1 2 3 15
mcs -out:"$tmpdir/worker.exe" "$here/Worker.cs" 1>&2
mono "$tmpdir/worker.exe"
