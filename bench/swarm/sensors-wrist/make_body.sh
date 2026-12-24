#!/bin/sh
# make_body.sh DEST: the K54 champion with the wrist-camera rung, ready to run.
set -e
here=$(cd "$(dirname "$0")" && pwd)
rm -rf "$1" && cp -r "$here/../../kitchen60/runs/2-unknown-k54/body" "$1"
cp "$here/module/wrist.py" "$1/"
gcc -O3 -march=x86-64-v3 -ffast-math -fno-finite-math-only -shared -fPIC "$here/module/wrist_eye.c" -o "$1/libwrist_eye.so" -lm
patch -s --no-backup-if-mismatch -d "$1" -p1 < "$here/module/motor.patch"
