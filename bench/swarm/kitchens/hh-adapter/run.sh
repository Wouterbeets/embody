#!/bin/bash
# run.sh NAME LAYOUT TASKS CAP_S [HH_REPO] [PROPOSE]  -> $SIM/hh/NAME   (TASKS "" = all eight)
# Needs the kitchen-setup recipe, and bubblewrap 0.11+ first in PATH: --world-overlay fails on Ubuntu 24.04's 0.9.
echo 1000 > /proc/$$/oom_score_adj      # if memory runs out, this run dies before a scored visit does
A=$(dirname "$(readlink -f "$0")"); E=${EMBODY:-/home/user/embody}; S=${SIM:-/home/user/sim}; HH=${5:-/home/user/hypothesis-harness}; D=$S/hh/$1
rm -rf "$D"; mkdir -p "$D/body"; cp -r "$E/bench/kitchen60/runs/2-unknown-k54/body" "$D/body/champion"
cp "$A/champion_shim.py" "$D/body/"; cp "$A/${6:-propose.py}" "$D/body/propose.py"
export PATH=$S/bin:$PATH; cd "$HH" && exec ./bin/hh run "$A/kitchen_world.py" --dir "$D" --json --world-python $S/venv/bin/python \
  --world-ro $S:$S --world-overlay $S/repos:$S/repos --world-ro $E:$E --world-ro /root/.local/share/uv:/root/.local/share/uv \
  --world-env MUJOCO_GL=egl --world-env OMP_NUM_THREADS=1 --world-env NUMBA_CACHE_DIR=/tmp/nb --world-env KW_VISIT=${VISIT:-$S/visit_frozen.py} \
  --world-env KW_LAYOUT=$2 --world-env "KW_TASKS=$3" --world-env KW_CAP_S=$4
