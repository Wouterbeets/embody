#!/bin/bash
# sum.sh TAG: one line per finished visit
cd /root/w/rr/$1; grep -h '"reason"' *.log | python3 -c "
import sys,json
for l in sys.stdin:
    d=json.loads(l); t=d['tasks'][0]; h=d['holds'].get(t); print(d['layout'],t,'HELD %.1f s'%h['took_s'] if h else 'no','falls',d['falls'],'invalid',d['invalid'],d['reason'])" | sort -k2,2 -k1n; for f in *.log; do grep -q '"reason"' $f || echo "running: $f $(grep '^{' $f | tail -n1 | cut -c1-150)"; done
