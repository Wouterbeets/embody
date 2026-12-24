#!/bin/sh
# usage: build.sh PATH_TO_EMBODY_COPY ; adds two files to a COPY of the science branch and builds a static server
set -e
here=$(cd "$(dirname "$0")" && pwd)
cp "$here/hhserve.go" "$1/bench/hydra/hhserve.go"
mkdir -p "$1/bench/hydra/hhserve" && cp "$here/main.go" "$1/bench/hydra/hhserve/main.go"
cd "$1" && CGO_ENABLED=0 go build -o "$here/world/hydra-serve" ./bench/hydra/hhserve
