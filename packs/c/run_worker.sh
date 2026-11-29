#!/bin/sh
# Meld T2 worker launcher for the C L2 spike pack.
# Build output goes to stderr; stdout is reserved for the protocol stream.

PACK_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd) || exit 1

if command -v cc >/dev/null 2>&1; then
  compiler=cc
elif command -v gcc >/dev/null 2>&1; then
  compiler=gcc
else
  echo "run_worker.sh: neither cc nor gcc is on PATH" >&2
  exit 1
fi

# /mnt/data is bind-mounted into the chroot used by the cc wrapper on the
# Linux test host. Elsewhere the normal temp directory is visible to the
# compiler and the worker alike.
if [ -d /mnt/data ]; then
  tmp_base=/mnt/data
else
  tmp_base=${TMPDIR:-/tmp}
fi
tmpdir=$(mktemp -d "$tmp_base/meld-c-worker.XXXXXX") || exit 1
trap 'rm -rf "$tmpdir"' 0 1 2 3 15

"$compiler" -std=c11 -O2 -I "$PACK_DIR" \
  "$PACK_DIR/marshal.c" "$PACK_DIR/worker.c" \
  -o "$tmpdir/worker" 1>&2 || exit 1

# Native Windows children need drive-letter paths for file I/O; the POSIX shell
# used for compiler and region execution needs the original Git Bash paths.
native_pack=$PACK_DIR
native_work=$tmpdir
if command -v cygpath >/dev/null 2>&1; then
  native_pack=$(cygpath -w "$PACK_DIR") || exit 1
  native_work=$(cygpath -w "$tmpdir") || exit 1
fi

MELD_PACK_DIR="$native_pack" MELD_WORK_DIR="$native_work" \
  MELD_SHELL_PACK_DIR="$PACK_DIR" MELD_SHELL_WORK_DIR="$tmpdir" \
  MELD_CC="$compiler" MELD_CC_STD="-std=c11" "$tmpdir/worker"
