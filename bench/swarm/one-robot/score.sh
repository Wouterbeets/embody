#!/bin/bash
# score.sh KITCHEN OUT_ROOT : the two scored outings of one kitchen, side by side (needs 10 GB of memory; about 90 minutes)
#   SIM is where the kitchen-setup script put its simulator (default /home/user/sim)
set -e
cd "$(dirname "$(readlink -f "$0")")"; PY=${SIM:-/home/user/sim}/venv/bin/python; K=$1; ROOT=$2; mkdir -p "$ROOT"
export MUJOCO_GL=egl
$PY outing.py --layout "$K" --seed 1001 --lessons "" --out "$ROOT/k$K-strung" > "$ROOT/k$K-strung.log" 2>&1 &
$PY outing.py --layout "$K" --seed 1001 --out "$ROOT/k$K-handover" > "$ROOT/k$K-handover.log" 2>&1 &
wait
tail -qn1 "$ROOT/k$K-strung.log" "$ROOT/k$K-handover.log"
