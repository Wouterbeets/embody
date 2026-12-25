# visit.sh LAYOUT CAP NAME [SEED]: the cabinet alone, in the scoring runner, with the real eye
case " 1 2 3 4 5 7 8 9 10 11 13 14 16 19 20 22 25 26 28 31 32 34 37 38 40 43 44 46 49 50 52 " in *" $1 "*) ;; *) echo "$1 closed"; exit 1;; esac
O=/tmp/v/$3; rm -rf $O; mkdir -p /tmp/v
MUJOCO_GL=egl OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 /home/user/sim/venv/bin/python /root/w/kit/kitchen/visit_senses.py --body ${BODY_DIR:-/home/user/f2/body} --layout $1 --tasks ${TASKS:-OpenCabinet} --cap-s $2 --seed ${4:-777} --senses ${SENSES:-tactile,lidar,wrist} --out $O > $O.log 2>&1
echo "$3 $(tail -1 $O.log | cut -c1-700)"
