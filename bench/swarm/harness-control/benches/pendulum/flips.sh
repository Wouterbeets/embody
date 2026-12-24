#!/bin/sh
R="nice -n 5 /home/user/venv/bin/python run.py --hh $1 --links $3"; O=results/$2_L$3
for f in 1500 500; do
$R --arm clock --seeds 1-6 --flip $f --mind repair --out $O"_clock_flip$f.json"
$R --arm disc --seeds 1-6 --flip $f --mind repair --max-wakes 20 --out $O"_disc_flip$f.json"
$R --arm self --seeds 1-6 --flip $f --mind repair --max-wakes 20 --out $O"_self_flip$f.json"
$R --arm self --seeds 1-6 --flip $f --mind none --out $O"_self_flip$f""_nomind.json"
done
$R --arm exact1 --seeds 1-3 --flip 1500 --mind repair --max-wakes 0 --out $O"_exact1_flip1500_unlimited.json"
$R --arm exact1 --seeds 1-3 --flip 1500 --mind repair --max-wakes 20 --out $O"_exact1_flip1500_cap20.json"
