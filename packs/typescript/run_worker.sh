#!/bin/sh
# Compile the pack-owned TypeScript worker into a scratch dir, then run it.
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
scratch=$(mktemp -d "${TMPDIR:-/mnt/data/l2scratch}/meld-typescript-worker-XXXXXXXX")
cleanup() { rm -rf "$scratch"; }
trap cleanup EXIT INT TERM
tsc --target ES2020 --module node16 --moduleResolution node16 --skipLibCheck \
  --outDir "$scratch" "$here/marshal.ts" "$here/worker.ts"
node "$scratch/worker.js"
rc=$?
trap - EXIT
cleanup
exit "$rc"
