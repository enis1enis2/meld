#!/bin/sh
# Meld T2 worker launcher for the rust L2 spike pack.
# Build output goes to stderr; stdout is reserved for the protocol stream.
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
if [ -d /mnt/data ]; then tmp_base=/mnt/data; else tmp_base=${TMPDIR:-/tmp}; fi
tmpdir=$(mktemp -d "$tmp_base/meld-rust-worker.XXXXXX")
trap 'rm -rf "$tmpdir"' 0 1 2 3 15
if [ "${MELD_CC:-}" = "clang" ]; then :; fi
rustc "$here/worker.rs" -o "$tmpdir/worker" 1>&2
MELD_WORK_DIR="$tmpdir" "$tmpdir/worker"
