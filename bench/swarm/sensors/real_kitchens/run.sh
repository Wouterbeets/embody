#!/bin/bash
# run.sh LAYOUT...   The sink task in real kitchens, with no extra sense, each alone, and all. Two visits at once (6 GB each); skips what is done.
# Needs swarm/kitchen-setup/setup.sh done. Copies itself to local disk first. Results: results/<arm>_<layout>.json beside this script.
D=$(dirname "$(readlink -f "$0")"); export D L=/home/user/sink_kit O=/home/user/runs/sink3; mkdir -p $L $O; cp -r $D/body $D/*.py $L/ 2>/dev/null
[ -d /home/user/kitchen-setup ] || cp -r $D/../../kitchen-setup /home/user/kitchen-setup
job() { k=$1 arm=$2; case $arm in none) x=;; lidar) x=lidar,imu;; wrist) x=wrist;; touch) x=tactile;; all) x=tactile,lidar,wrist,imu;; esac
  [ -s $D/results/${arm}_$k.json ] && exit 0
  o=$O/${arm}_$k; rm -rf $o; mkdir -p $o
  MUJOCO_GL=egl OMP_NUM_THREADS=1 /home/user/sim/venv/bin/python $L/visit_senses.py --senses "$x" --body $L/body --layout $k --tasks PickPlaceCounterToSink --cap-s 120 --out $o > $o/log 2>&1
  [ $? = 0 ] && ! grep -q '"reason": "error' $o/receipt.json && cp $o/receipt.json $D/results/${arm}_$k.json || echo "FAILED $arm $k: $(tail -c 300 $o/log)"; }
export -f job
for k in "$@"; do for a in none wrist touch lidar all; do echo $k $a; done; done | xargs -P ${P:-2} -L1 bash -c 'job $0 $1'
