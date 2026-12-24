#!/bin/sh
# reduced cell set for higher link counts. usage: high.sh HHDIR TAG LINKS...
H=$1;T=$2;shift 2
for L in $*; do R="nice -n 5 /home/user/venv/bin/python run.py --hh $H --links $L"; O=results/$T"_L"$L
nice -n 5 ./gate_ref.sh $L
$R --arm clock --seeds 1-6 --out $O"_clock_s1-6.json"
$R --arm clock --seeds 7-12 --out $O"_clock_s7-12.json"
$R --arm self --seeds 1-6 --out $O"_self_s1-6.json"
$R --arm self --seeds 1-6 --flip 1500 --mind repair --max-wakes 20 --out $O"_self_flip1500.json"
$R --arm disc --seeds 1-6 --flip 1500 --mind repair --max-wakes 20 --out $O"_disc_flip1500.json"
$R --arm self --seeds 1-6 --flip 500 --mind repair --max-wakes 20 --out $O"_self_flip500.json"
$R --arm gag2 --seeds 1-6 --out $O"_gag2_s1-6.json"
done
