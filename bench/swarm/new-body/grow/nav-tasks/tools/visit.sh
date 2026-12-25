# visit.sh LAYOUT TASKS CAP NAME [SEED [SENSES]]: one visit in the scoring runner with the real eye
L=$1; case " 6 12 15 17 18 21 23 24 27 29 30 33 35 36 39 41 42 45 47 48 51 53 54 55 56 57 58 59 60 " in *" $L "*) echo "$L closed"; exit 1;; esac; O=/root/v/$4; rm -rf $O; mkdir -p /root/v
MUJOCO_GL=egl OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 /home/user/sim/venv/bin/python /root/w/kitchen/${RUNNER:-visit_senses.py} --body ${BODY_DIR:-/root/w/body} --layout $L --tasks $2 --cap-s $3 --seed ${5:-777} --senses ${6:-tactile,lidar,wrist} --out $O > $O.log 2>&1
echo "$4 $(tail -1 $O.log | cut -c1-900)"
