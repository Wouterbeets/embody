#!/bin/bash
# grid.sh "L,L" "ERR ERR.." K=V...: one short line per try
L=$1; ES=$2; shift 2; cd /root/w
for e in $ES; do timeout 500 venv/bin/python fx/stand.py ${SK:-open_microwave} $L --err=$e --cap ${C:-26} --set "$@" 2>&1 | python3 -c "
import sys,json
for l in sys.stdin:
    if l[0]!='{': continue
    d=json.loads(l); print('$e',d['layout'],'ok ' if d['held'] else 'NO ',d['s'],'falls',d['falls'],'peak',d['peak'],'tries',d['tries'],d['missed'],d['why'],flush=True)
"; done
