#!/bin/sh
# Compile the pack-owned TypeScript worker into a scratch dir, then run it.
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
scratch=${TMPDIR:-/mnt/data/l2scratch}/meld-tsx-worker-$$
mkdir -p "$scratch"
cleanup() { rm -rf "$scratch"; }
trap cleanup EXIT INT TERM
tsc --target ES2020 --module commonjs --moduleResolution node --skipLibCheck --jsx react \
  --outDir "$scratch" "$here/marshal.ts" "$here/worker.tsx"
node "$scratch/worker.js"
rc=$?
trap - EXIT
cleanup
exit "$rc"
