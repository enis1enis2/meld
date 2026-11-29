#!/bin/sh
# Meld T2 worker launcher for the ocaml L2 spike pack.
# Build output goes to stderr; stdout is reserved for the protocol stream.
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
if [ -d /mnt/data ]; then tmp_base=/mnt/data; else tmp_base=${TMPDIR:-/tmp}; fi
tmpdir=$(mktemp -d "$tmp_base/meld-ocaml-worker.XXXXXX")
trap 'rm -rf "$tmpdir"' 0 1 2 3 15
ocamlc -I /usr/lib/ocaml/yojson unix.cma /usr/lib/ocaml/yojson/yojson.cma "$here/Worker.ml" -o "$tmpdir/worker" 1>&2
if [ -x /usr/sbin/chroot ] && [ -d /mnt/data/pkgmgr/debian-root ]; then
  exec /usr/sbin/chroot /mnt/data/pkgmgr/debian-root /bin/sh -c 'cd "$1" || exit 1; shift; exec "$@"' sh "$PWD" "$tmpdir/worker"
fi
exec "$tmpdir/worker"
