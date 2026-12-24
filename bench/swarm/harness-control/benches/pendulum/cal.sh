#!/bin/sh
# guard tolerance = 2x the largest nominal 10-tick error on seeds 1-6 (offline/calib.py); false alarms then tested on 7-12
V=$1;T=$2;c(){ L=$1;t="{\"vx\":$2,\"tip_z\":$3}";R="nice -n 5 ./run.py --hh $V --links $L --arm self --tol $t";
$R --seeds 7-12 --out results/$T""_L$L""_selfcal_s7-12.json
$R --seeds 7-12 --flip 1500 --mind repair --max-wakes 20 --out results/$T""_L$L""_selfcal_flip1500_s7-12.json; }
c 2 0.0002 0.00002;c 3 0.0008 0.00002;c 7 0.33 0.00014;c 6 0.075 0.00002;c 5 0.012 0.00004;c 4 0.003 0.00002
