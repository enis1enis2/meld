#!/bin/sh
# Meld T2 worker launcher for the ruby L2 spike pack.
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
exec ruby "$here/worker.rb"
