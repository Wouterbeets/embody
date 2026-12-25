"""What the works part told: ev.py RUN"""
import sys,json,glob
for f in sorted(glob.glob(f"/tmp/v/{sys.argv[1]}/**/*.jsonl",recursive=True)):
    for l in open(f):
        if '"work.' not in l and 'error' not in l.lower() : continue
        try: e=json.loads(l)
        except: continue
        d=e.get("data",e); print(f.split("/")[-1][:8],e.get("tick"),str({k:v for k,v in e.items() if k not in("tick","rev","wall","ts")})[:int(sys.argv[2]) if len(sys.argv)>2 else 230])
