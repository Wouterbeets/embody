#!/bin/sh
# all cells for one harness version. usage: cells.sh HHDIR TAG LINKS
R="nice -n 5 /home/user/venv/bin/python run.py --hh $1 --links $3"; O=results/$2_L$3
[ -f $O"_clock_s1-6.json" ] || $R --arm clock --seeds 1-6 --out $O"_clock_s1-6.json"
$R --arm clock --seeds 7-12 --out $O"_clock_s7-12.json"
$R --arm exact1 --seeds 1-6 --out $O"_exact1_s1-6.json"
$R --arm exact10 --seeds 1-6 --out $O"_exact10_s1-6.json"
$R --arm disc --seeds 1-6 --out $O"_disc_s1-6.json"
$R --arm self --seeds 1-6 --out $O"_self_s1-6.json"
for k in 2 5 10; do $R --arm gag$k --seeds 1-6 --out $O"_gag$k""_s1-6.json"; done
for k in 2 5; do $R --arm gag$k --boost --seeds 1-6 --out $O"_gag$k""_boost_s1-6.json"; done
for k in 2 5 10; do $R --arm gag$k --null hold --seeds 1-6 --out $O"_gag$k""_hold_s1-6.json"; done
