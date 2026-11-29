#!/bin/sh
# Meld T2 worker launcher for the haskell L2 spike pack.
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
exec runghc "$here/Worker.hs"
