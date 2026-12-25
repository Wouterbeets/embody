#!/bin/bash
# duel.sh KITCHEN OUT_ROOT : PLAN2.md, one kitchen: the same handover lessons over the old and the new kitchen body, side by side (10 GB of memory, about 90 minutes)
set -e
cd "$(dirname "$(readlink -f "$0")")"; PY=${SIM:-/home/user/sim}/venv/bin/python; K=$1; ROOT=$2; mkdir -p "$ROOT"
NEW=../loop/rounds/Q29-one-kitchen-body/candidate
export MUJOCO_GL=egl
$PY outing.py --layout "$K" --seed 1001 --out "$ROOT/k$K-champion" > "$ROOT/k$K-champion.log" 2>&1 &
$PY outing.py --layout "$K" --seed 1001 --kitchen-body "$NEW" --out "$ROOT/k$K-joined" > "$ROOT/k$K-joined.log" 2>&1 &
wait
tail -qn1 "$ROOT/k$K-champion.log" "$ROOT/k$K-joined.log"
