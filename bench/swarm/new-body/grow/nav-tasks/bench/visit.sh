# visit.sh LAYOUT TASKS CAP NAME [SEED]: one visit in the scoring runner with the real eye
L=$1; [ $((L%6)) = 0 ] && exit 1; O=/root/v/$4; rm -rf $O; mkdir -p /root/v
MUJOCO_GL=egl OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 /home/user/sim/venv/bin/python /root/w/kitchen/visit_senses.py --body /root/w/body --layout $L --tasks $2 --cap-s $3 --seed ${5:-777} --senses lidar --out $O > $O.log 2>&1
echo "$4 $(tail -1 $O.log | cut -c1-900)"
