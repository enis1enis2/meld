#!/bin/sh
# Meld T2 worker launcher for the dart L2 spike pack.
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
exec dart "$here/worker.dart"
