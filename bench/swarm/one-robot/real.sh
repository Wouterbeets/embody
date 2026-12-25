#!/bin/bash
# real.sh ROOT KITCHEN:REQUEST... : exam requests in simulated kitchens, two at a time (10 GB of memory); a mind has to answer the letters in ROOT/<request>/mind
cd "$(dirname "$(readlink -f "$0")")"; PY=${SIM:-/home/user/sim}/venv/bin/python; ROOT=$1; shift; mkdir -p "$ROOT"
export MUJOCO_GL=egl PY ROOT
one() { K=${1%%:*}; R=${1##*:}; $PY outing.py --mind --layout "$K" --seed 2001 --request requests/exam.json:"$R" --kitchen-body ../loop/rounds/Q29-one-kitchen-body/candidate --out "$ROOT/$R" > "$ROOT/$R.log" 2>&1; touch "$ROOT/$R/mind/over"; }
export -f one
printf '%s\n' "$@" | xargs -P 2 -I{} bash -c 'one {}'
