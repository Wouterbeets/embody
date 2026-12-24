#!/bin/bash
# run_real.sh OUT   The 40 kitchens of PREREG-REAL.md, both bodies, two visits at once (6 GB each: a third runs out of memory).
# Needs ../kitchens/setup/setup.sh done. Skips visits that ended by themselves; one that was killed has no log line with its last receipt.
D=$(dirname "$(readlink -f "$0")"); export D O=$(readlink -m "$1") CHAMPION=$D/../../kitchen60/runs/2-unknown-k54/body VISIT=${VISIT:-/home/user/kitchen-setup/visit.py}
mkdir -p "$O"; [ -d "$O/.fair_body" ] || python3 $D/make_fair_body.py $CHAMPION "$O/.fair_body"
visit() { o=$O/$1/k$2; [ -f $o/ended ] && return
  [ $1 = fair ] && b=$O/.fair_body || b=$CHAMPION
  [ -d $o ] && echo "$1 $2" >> $O/again.txt; rm -rf $o; mkdir -p $o
  MUJOCO_GL=egl OMP_NUM_THREADS=1 /home/user/sim/venv/bin/python $D/visit_watch.py --body $b --layout $2 --seed 4242 --tasks PickPlaceCounterToSink --cap-s 120 --out $o > $o/log 2>&1 \
    && ! grep -q '"reason": "\(error\|servo_died\)' $o/receipt.json && touch $o/ended || echo "FAILED $1 $2"; }
export -f visit
for k in $(seq 13 59); do [ $((k % 6)) = 0 ] || for a in champion fair; do echo $a $k; done; done | xargs -P2 -L1 bash -c 'visit $0 $1'
echo "ended: $(ls $O/*/k*/ended | wc -l) of 80"
