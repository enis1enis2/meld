#!/bin/sh
# Meld T2 worker launcher for the php L2 spike pack.
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
exec php "$here/worker.php"
