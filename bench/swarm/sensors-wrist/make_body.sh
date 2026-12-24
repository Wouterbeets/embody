#!/bin/sh
# make_body.sh DEST [BODY]: BODY (default: the K54 champion of this repository) with the wrist-camera rung, ready to run.
set -e
here=$(cd "$(dirname "$0")" && pwd)
from=${2:-$here/../../kitchen60/runs/2-unknown-k54/body}
[ ! -e "$1" ] || { echo "$1 exists" >&2; exit 1; }
cp -r "$from" "$1"
cp "$here/module/wrist.py" "$here/module/wrist_hand.bin" "$1/"
gcc -O3 -march=x86-64-v3 -ffast-math -fno-finite-math-only -shared -fPIC "$here/module/wrist_eye.c" -o "$1/libwrist_eye.so" -lm
patch -s --no-backup-if-mismatch -d "$1" -p1 < "$here/module/motor.patch"
