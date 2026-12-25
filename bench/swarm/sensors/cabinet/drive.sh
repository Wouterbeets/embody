#!/bin/bash
# drive.sh TAG BODY CHOICE KITCHENS...
cd /home/user/w/cab; export MUJOCO_GL=egl OMP_NUM_THREADS=1 PYTHONPATH=/home/user/embody/bench/robocasa
T=$1 B=$2 C=$3; shift 3
for k in "$@"; do rm -rf jobs/$k; mkdir -p jobs/$k; python3 mk.py $T $B $k $C; n=$(ls jobs/$k/*.json | wc -l)
/home/user/sim/venv/bin/python kit/Q18/tools/pullbench.py $k $B jobs/$k --off 0,0,0 --workers 4 > bench_${T}_$k.log 2>&1 & p=$!
while kill -0 $p 2>/dev/null; do [ $(ls out/$T-k$k-*.json 2>/dev/null | wc -l) -ge $n ] && touch jobs/$k/stop; sleep 2; done; done
