#!/bin/sh
for L in 2 3; do for k in 2 5 10; do nice -n 5 /home/user/venv/bin/python run.py --hh $1 --links $L --arm bal$k --seeds 1-6 --out results/$2_L$L""_bal$k""_s1-6.json; done; done
