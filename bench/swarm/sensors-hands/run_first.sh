#!/bin/bash
# run_first.sh OUT KITCHEN...   The visits of PREREG-FIRST.md to these kitchens: three seeds, three bodies, two visits at once (6 GB each: a third runs out of memory).
# Needs ../kitchens/setup/setup.sh done. Safe to start again: visits that ended by themselves are kept, killed ones are run again and named in again.txt.
D=$(dirname "$(readlink -f "$0")"); export D O=$(readlink -m "$1") VISIT=${VISIT:-/home/user/kitchen-setup/visit.py}; shift
B=$D/../../kitchen60/runs/2-unknown-k54/body; mkdir -p "$O/bodies"
[ -d "$O/bodies/champion" ] || cp -r $B "$O/bodies/champion"
[ -d "$O/bodies/grasp" ] || python3 $D/make_real_body.py $B "$O/bodies/grasp"
[ -d "$O/bodies/push" ] || python3 $D/make_real_body.py $B "$O/bodies/push" push
visit() { o=$O/$1/k$2-$3; [ -f $o/ended ] && return
  [ -d $o ] && echo "$1 $2 $3" >> $O/again.txt; rm -rf $o; mkdir -p $o
  MUJOCO_GL=egl OMP_NUM_THREADS=1 /home/user/sim/venv/bin/python $D/visit_watch.py --body $O/bodies/$1 --layout $2 --seed $3 --tasks PickPlaceCounterToSink --cap-s 120 --out $o > $o/log 2>&1 \
    && ! grep -q '"reason": "\(error\|servo_died\)' $o/receipt.json && touch $o/ended || echo "FAILED $1 $2 $3"; }
export -f visit
for k in "$@"; do for s in ${SEEDS:-9101 9102 9103}; do for a in champion grasp push; do echo $a $k $s; done; done; done | xargs -P2 -L1 bash -c 'visit $0 $1 $2'
echo "ended: $(ls $O/*/k*/ended | wc -l)"
