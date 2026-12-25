import json,glob,os,re
from collections import defaultdict
FREE={1,2,3,4,5,7,8,9,10,11,13,14,16,19,20,22,25,26,28,31,32,34,37,38,40,43,44,46,49,50,52}
new=lambda f: os.path.getmtime(f)>1798174800   # 25 Dec 05:00 UTC, current skills
D=defaultdict(list)
fs=[(f,f.split('/')[3]) for f in glob.glob('/root/v/*/state/events.jsonl')]
for d in ('eight-tasks','v11','v12'): fs+=[(f,os.path.basename(f)[:-13]) for f in glob.glob(f'/mnt/project-files/swarm/new-body/checks/{d}/*.events.jsonl')]
for f,n in fs:
    k=re.findall(r'\d+',n)
    if not k or int(k[-1]) not in FREE or not new(f): continue      # by name first: closed kitchens are never opened
    st=None
    for l in open(f):
        try: r=json.loads(l)
        except: continue
        p=r.get("payload") or {}
        if r.get("name")=="work.stance": st=p
        if r.get("name")=="bet.result" and p.get("role")=="attempt" and st:
            D[p["id"]].append((st["err"][0],st["err"][1],p["outcome"]=="kept",n,p.get("why"))); st=None
for k,v in D.items():
    print(k,sum(x[2] for x in v),'/',len(v))
    for x in sorted(v,key=lambda x:x[:2]):
        if not x[2] or x[0]>-0.012: print("   ",x)
