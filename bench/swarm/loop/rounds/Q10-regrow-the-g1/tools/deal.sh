#!/bin/sh
# deal.sh ROOT: folders for 16 growers, 4 per arm, in shuffled launch order
cd "$(dirname "$0")" || exit 1
for arm in $(for i in 1 2 3 4; do echo notes none both code; done | tr ' ' '\n' | shuf); do ~/v/bin/python grow.py new "$1" "$arm" ../notes-given.md; done
