#!/bin/sh
# original gate.py, unmodified, on the same body without hh. usage: gate_ref.sh LINKS
cd /home/user/swarm/benches/pendulum; D=/tmp/pend_gate$1; rm -rf $D; mkdir -p $D
cp body/ctl.so $D; cp body/plan$1.bin $D/plan.bin; cp body_src/propose.py $D; echo '{"bet":"clock"}' > $D/cfg.json
EMBODY_CANDIDATE="/home/user/venv/bin/python -u direct.py $D" /home/user/venv/bin/python /home/user/embody/bench/pendulum/gate.py --links $1 --check-guard > results/ref_gate_L$1.json
/home/user/venv/bin/python -c "
import json;d=json.load(open('results/ref_gate_L$1.json'));print($1,d['verdict'],d.get('guard_calibration'))"
