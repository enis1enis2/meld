#!/bin/sh
# Meld T2 worker launcher for the go L2 spike pack.
# Build output goes to stderr; stdout is reserved for the protocol stream.
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
if [ -d /mnt/data ]; then tmp_base=/mnt/data; else tmp_base=${TMPDIR:-/tmp}; fi
# Cache the worker binary by source checksum: CI spawns several workers per run
# and a cold `go build` per spawn can exceed the harness read ceiling.
cache_dir="$tmp_base/meld-go-worker-cache"
mkdir -p "$cache_dir"
key=$(cksum "$here/worker.go" | awk '{print $1}')
bin="$cache_dir/worker-$key"
# Go appends .exe on Windows; accept either spelling.
if [ -x "$bin.exe" ]; then bin="$bin.exe"; fi
if [ ! -x "$bin" ]; then
  build_dir=$(mktemp -d "$cache_dir/build.XXXXXX")
  go build -o "$build_dir/worker" "$here/worker.go" 1>&2
  if [ -f "$build_dir/worker.exe" ]; then
    mv "$build_dir/worker.exe" "$cache_dir/worker-$key.exe"
    bin="$cache_dir/worker-$key.exe"
  else
    mv "$build_dir/worker" "$cache_dir/worker-$key"
    bin="$cache_dir/worker-$key"
  fi
  rm -rf "$build_dir"
fi
tmpdir=$(mktemp -d "$tmp_base/meld-go-worker.XXXXXX")
trap 'rm -rf "$tmpdir"' 0 1 2 3 15
MELD_WORK_DIR="$tmpdir" "$bin"
