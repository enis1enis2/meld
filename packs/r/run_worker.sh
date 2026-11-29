#!/bin/sh
# Meld T2 worker launcher for the r L2 spike pack.
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
exec Rscript "$here/worker.R"
