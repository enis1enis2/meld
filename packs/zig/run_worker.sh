#!/bin/sh
# Meld T2 worker launcher for the zig L2 spike pack.
# Build output goes to stderr; stdout is reserved for the protocol stream.
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
if [ -d /mnt/data ]; then tmp_base=/mnt/data; else tmp_base=${TMPDIR:-/tmp}; fi
tmpdir=$(mktemp -d "$tmp_base/meld-zig-worker.XXXXXX")
trap 'rm -rf "$tmpdir"' 0 1 2 3 15
zig build-exe "$here/worker.zig" -femit-bin="$tmpdir/worker" 1>&2
MELD_WORK_DIR="$tmpdir" "$tmpdir/worker"
