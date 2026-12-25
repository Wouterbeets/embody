import json,glob,os,re
FREE={1,2,3,4,5,7,8,9,10,11,13,14,16,19,20,22,25,26,28,31,32,34,37,38,40,43,44,46,49,50,52}
for d in ('v11','v12'):
    for f in sorted(glob.glob(f'/mnt/project-files/swarm/new-body/checks/{d}/*.events.jsonl')):
        n=os.path.basename(f)[:-13]; k=re.findall(r'\d+',n)
        if not k or int(k[-1]) not in FREE: print(d,n,"skipped"); continue
        sc=[];t=0;m=[]
        for l in open(f):
            try:r=json.loads(l)
            except:continue
            p=r.get("payload") or {}; t=max(t,p.get("tick",0)*.002)
            if r.get("name")=="body.scene": sc.append((p["task"],round(t)))
            if r.get("name")=="work.miss": m.append((round(t),sc[-1][0] if sc else "OpenDrawer",p.get("why"),p.get("phase"),p.get("off")))
        print(d,n,"now",sc[-1] if sc else "OpenDrawer","t",round(t),"misses",m, "DONE" if os.path.exists(f.replace('.events.jsonl','.json')) else "")
