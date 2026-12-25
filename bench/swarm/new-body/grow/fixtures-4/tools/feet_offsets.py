import json,glob,math,sys
for d in sorted(glob.glob('/root/w/rr/m[1-7]/OpenMicrowave-*/')+glob.glob('/root/w/rr/m*/TurnOn*-*/')):
    try: ev=[json.loads(l) for l in open(d+'state/events.jsonl')]; H=[json.loads(l) for l in open(d+'history/ticks.jsonl')]
    except Exception: continue
    st=[e['payload'] for e in ev if e['name']=='work.stance']
    if not st: continue
    s=st[0]; t0=s['tick']
    near=lambda t: min(H,key=lambda h:abs(h['tick']-t))['pos']
    import numpy as np
    sp=np.array(s['spot'][:2]); p=np.array(near(t0)[:2]); v=sp-p; into=np.round(v/np.abs(v).max()) ; into=np.where(np.abs(v)==np.abs(v).max(),np.sign(v),0)
    right=np.array((into[1],-into[0]))
    out=[]
    for dt in (0,200,1000,3000):
        q=np.array(near(t0+dt)[:2])-sp; out.append((round(float(q@right),3),round(float(-q@into),3)))
    print(d.split('/')[-3:-1],'low' if s['spot'][2]<1.46 else 'high','goto err',s['err'],'right,back of spot at +0,.4,2,6 s:',out)
