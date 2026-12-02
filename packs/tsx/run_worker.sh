#!/bin/sh
# Compile the pack-owned TypeScript worker into a scratch dir, then run it.
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
scratch=$(mktemp -d "${TMPDIR:-/mnt/data/l2scratch}/meld-tsx-worker-XXXXXX")
cleanup() { rm -rf "$scratch"; }
trap cleanup EXIT INT TERM
# Disabling strict mode keeps the worker compiling on TypeScript 6 defaults
# (noImplicitAny, useUnknownInCatchVariables) without weakening runtime checks.
tsc --target ES2020 --module node16 --moduleResolution node16 --strict false \
  --skipLibCheck --jsx react --outDir "$scratch" "$here/marshal.ts" "$here/worker.tsx"
# Region source is transpiled in-process; the lexer is the same compiler tsc
# just used, resolved through Node's module paths. An absent compiler leaves
# regions as plain JavaScript instead of blocking the handshake.
ts_lib=$(node -e 'try { console.log(require("path").dirname(require.resolve("typescript"))) } catch (e) { process.exit(1) }' 2>/dev/null || true)
node "$scratch/worker.js" "$ts_lib"
rc=$?
trap - EXIT
cleanup
exit "$rc"
