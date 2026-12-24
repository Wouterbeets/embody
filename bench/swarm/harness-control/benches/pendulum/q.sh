V=/home/user/hypothesis-harness
nice -n 5 ./run.py --links 2 --arm disc --flip 1500 --steps 6000 --mind repair --max-wakes 20 --out results/v0_L2_disc_flip1500_12s.json
./bal.sh $V v0
./high.sh $V v0 7 6 5 4
