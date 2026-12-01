#!/bin/sh
# Meld T2 worker launcher for the go L2 spike pack.
# Build output goes to stderr; stdout is reserved for the protocol stream.
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
if [ -d /mnt/data ]; then tmp_base=/mnt/data; else tmp_base=${TMPDIR:-/tmp}; fi
cache_dir="$tmp_base/meld-go-worker-cache"
mkdir -p "$cache_dir"
bin="$cache_dir/worker-$(cksum "$here/worker.go" | awk '{print $1}')"
if [ ! -x "$bin" ]; then
  tmpbin="$bin.$$"
  go build -o "$tmpbin" "$here/worker.go" 1>&2
  mv "$tmpbin" "$bin"
fi
tmpdir=$(mktemp -d "$tmp_base/meld-go-worker.XXXXXX")
trap 'rm -rf "$tmpdir"' 0 1 2 3 15
MELD_WORK_DIR="$tmpdir" "$bin"
