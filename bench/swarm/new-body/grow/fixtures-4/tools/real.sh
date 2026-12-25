#!/bin/bash
# real.sh TASK LAYOUT CAP OUT [BODY]: one judged visit with the real eye's senses
L=$2; [ $((L%6)) = 0 ] && exit 1
MUJOCO_GL=egl OMP_NUM_THREADS=1 /home/user/sim/venv/bin/python /root/w/kit/kitchen/visit_senses.py --body ${5:-/root/w/body} --layout $L --tasks $1 --cap-s $3 --senses ${SENSES:-tactile,lidar,wrist} --out $4 > $4.log 2>&1
tail -1 $4.log
