#!/bin/bash
# whole.sh SEED KITCHENS...  whole cabinet visits: the robot's own eye against the exact handles
cd /home/user/w/cab; s=$1; shift
one() { k=$1 s=$2 a=$3; o=whole/${a}_${s}_$k; [ -s $o/receipt.json ] && ! grep -q '"reason": "error' $o/receipt.json && exit 0; rm -rf $o; mkdir -p $o; b=wip2; x=; [ $a = exact ] && b=wip2x x=--tell
MUJOCO_GL=egl OMP_NUM_THREADS=1 /home/user/sim/venv/bin/python watch.py $PWD/$b $k $s 150 $o $x > $o/log 2>&1; }
export -f one; for k in "$@"; do for a in own exact; do echo $k $s $a; done; done | xargs -P 2 -L1 bash -c 'one $0 $1 $2'
