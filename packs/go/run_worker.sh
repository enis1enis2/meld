#!/bin/sh
# Meld T2 worker launcher for the go L2 spike pack.
# Build output goes to stderr; stdout is reserved for the protocol stream.
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
if [ -d /mnt/data ]; then tmp_base=/mnt/data; else tmp_base=${TMPDIR:-/tmp}; fi
tmpdir=$(mktemp -d "$tmp_base/meld-go-worker.XXXXXX")
trap 'rm -rf "$tmpdir"' 0 1 2 3 15
bin="$tmpdir/worker"
go build -o "$bin" "$here/worker.go" 1>&2
MELD_WORK_DIR="$tmpdir" "$bin"
