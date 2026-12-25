#!/bin/bash
# trials.sh NAME BODY REPEATS LAYOUT... : the tap alone, 150 simulated s, seed 977 (the tap's seed in a full visit). Skips trials that have a receipt.
S=${SIM:-/home/user/sim}; O=$S/tap/$1; B=$2; N=$3; shift 3; mkdir -p "$O"; cd "$S" || exit 1; export MUJOCO_GL=egl OMP_NUM_THREADS=1
for r in $(seq "$N"); do for k in "$@"; do
  [ -f "$O/k$k-r$r.json" ] && continue
  venv/bin/python visit_frozen.py --body "$B" --layout "$k" --seed 977 --tasks TurnOnSinkFaucet --cap-s 150 --out "$O/k$k-r$r" > "$O/k$k-r$r.log" 2>&1
  cp "$O/k$k-r$r/receipt.json" "$O/k$k-r$r.json"
done; done; touch "$O/done"
