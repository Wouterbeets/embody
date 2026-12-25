#!/bin/sh
# make_body.sh DEST [BODY]: BODY (default: the K54 champion of this repository) with every sense module found beside this script.
# One body for every arm: a module sleeps until its sense is on the wire, so `--senses` alone decides what it uses.
set -e
here=$(cd "$(dirname "$0")" && pwd)
from=${2:-$here/../../kitchen60/runs/2-unknown-k54/body}
[ ! -e "$1" ] || { echo "$1 exists" >&2; exit 1; }
cp -r "$from" "$1"
into() { patch -s --no-backup-if-mismatch -d "$1" -p1 < "$2"; }
cp "$here/lidar/whereabouts.py" "$1/"
gcc -O3 -march=x86-64-v3 -ffast-math -shared -fPIC "$here/lidar/lidar_map.c" -o "$1/liblidar_map.so" -lm
into "$1" "$here/lidar/motor.patch"
if [ -d "$here/wrist/module" ]; then
    cp "$here/wrist/module/wrist.py" "$here"/wrist/module/*.bin "$1/"
    gcc -O3 -march=x86-64-v3 -ffast-math -fno-finite-math-only -shared -fPIC "$here/wrist/module/wrist_eye.c" -o "$1/libwrist_eye.so" -lm
    into "$1" "$here/wrist/module/motor.patch"
fi
if [ -d "$here/hands" ]; then
    cp "$here/hands/grasp.py" "$1/"
    into "$1" "$here/hands/motor.patch"
fi
