K="--starts held3.npz --n 100 --kinds counter,wedged"
echo v5; python world_eval.py --body ../b_v5 $K --out cmp_v5.json
echo blind2; python world_eval.py --body ../b_blind2 $K --out cmp_blind2.json
echo sense, both senses off; python world_eval.py --body ../b_sense $K --out cmp_sense_off.json
echo sense, lidar and touch; python world_eval.py --body ../b_sense $K --senses tactile,lidar --out cmp_sense_on.json
