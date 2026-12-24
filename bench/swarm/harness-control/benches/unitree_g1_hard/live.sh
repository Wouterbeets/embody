# live.sh HH SEED TAG [extra run.py args]: start a live-mind wall-clock cell, block until the wake packet lands, show what a jailed mind sees
cd /home/user/swarm/benches/unitree_g1_hard; HH=$1 SEED=$2 TAG=$3; shift 3
R=/tmp/g1hard_runs/$(basename $HH)-$TAG-dual_stack-$SEED-wall; rm -rf $R
nohup /home/user/venv/bin/python run.py --hh $HH --wall --arms dual_stack --seeds $SEED --mind /home/user/swarm/tools/relay_mind.py --timeout 3000 --tag $TAG --out results/live.json "$@" > live_$TAG_$SEED.log 2>&1 &
until [ -s $R/history/wake_0001.json ] && [ -f $R/try/mapping.json ]; do sleep 0.1; done
python3 -c "
import json;w=json.load(open('$R/history/wake_0001.json'));print('reason',w['reason'],'result',str(w['result'])[:200],'t',w['state']['t'])
s=w['state'];s.pop('echo',None);print(json.dumps(s)[:1500]);print(w['body_files'])"
cat $R/try/mapping.json; sed -n 3,5p $R/try/propose.py; echo $R/try
