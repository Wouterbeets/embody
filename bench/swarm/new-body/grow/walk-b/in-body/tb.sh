#!/bin/bash
# tb.sh BODY SEEDS TAG [extra bench args]
cd ~/w/ib; b=$1; s=$2; t=$3; shift 3; rm -f land_$t.jsonl
LAND_LOG=$PWD/land_$t.jsonl OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 ../venv/bin/python nav-tasks/bench/bench_tasks.py --body $b --seeds $s --sensors sensors --seconds 60 --jobs 4 --out task_$t.json "$@" 2>&1 | tail -${LINES_OUT:-20} | cut -c1-420
