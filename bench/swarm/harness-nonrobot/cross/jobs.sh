#!/bin/bash
# usage: jobs.sh LABEL HHPATH ; prints one job per line, reflexes identical for every harness
R=${LAB:-/home/user/lab}; L=$1; H=$2; O=$R/cross/$L; mkdir -p $O
for r in visit blocking smuggled nextreceipt; do echo "python3 $R/causality/out/run_bench.py --hh $H --reflex $r --seeds 0-29 --workers 1 --out $O/caus_$r.json"; done
for r in off alarm_snapshot bet_snapshot bet_cold; do echo "python3 $R/evo_field/out/run_bench.py --hh $H --bench evo_slot --reflex $r --seeds 301 302 303 --jobs 1 --out $O/evo_$r.json"; done
for r in const rules ctx audit audit_epoch trust_mind private; do echo "python3 $R/evo_field/out/run_bench.py --hh $H --bench field --reflex $r --seeds $(seq -s' ' 17 48) --jobs 1 --out $O/field_$r.json"; done
for r in pair_self family grid; do echo "python3 $R/hydra/out/run_bench.py --hh $H --reflex $r --seeds 101 102 103 104 105 --organs 128 --out $O/hydra_$r.json"; done
for r in baseline smart clean pub_frozen; do echo "python3 $R/substrate/out/run_bench.py --hh $H --reflex $r --seeds test --out $O/sub_$r.json"; done
echo "python3 $R/secmon/out/run_bench.py --hh $H --reflex stage1 --mind evidence --sla 5 --seeds 1001-1012 --jobs 1 --out $O/sec_evidence.json"
echo "python3 $R/secmon/out/run_bench.py --hh $H --reflex stage1 --mind none --sla 5 --seeds 1001-1012 --jobs 1 --out $O/sec_nomind.json"
