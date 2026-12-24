"""Paired per-seed table vs the re-run cut arm; bootstrap over 5 seeds (coarse: only 5 units)."""
import json,random
from statistics import fmean
from pathlib import Path
R=Path(__file__).parent/'results'; random.seed(0)
ref=json.load(open(R/'ref_eval.json'))['scales']['1024']; col=lambda a:{r['seed']:r['score'] for r in ref[a]['runs']}
cut=col('cut'); S=sorted(cut)
def ci(d): b=sorted(fmean(random.choices(d,k=len(d))) for _ in range(10000)); return b[250],b[9749]
rows=[('published '+a,'-',col(a)) for a in ('cut','es_spsa','swarm')]; cost={}
for f in ('base_a','base_b','recency','forget','ledger','recency-forget'):
    d={}
    for r in json.load(open(R/f'eval_{f}.json'))['runs']: d.setdefault(r['reflex'],{})[r['seed']]=r['score']; cost.setdefault((f.split('_')[0],r['reflex']),[]).append(r['harness_us_per_tick'])
    rows+=[(f.split('_')[0],k,v) for k,v in d.items()]
out=[]
for h,k,v in rows:
    d=[v[s]-cut[s] for s in S]; lo,hi=ci(d); c=cost.get((h,k))
    out.append(dict(hh=h,reflex=k,per_seed=[v[s] for s in S],mean=fmean(v.values()),minus_cut=fmean(d),ci=[lo,hi],passes=fmean(d)>=.25))
    print(f"{h:18}{k:17}"," ".join(f"{v[s]:.4f}" for s in S),f"mean {fmean(v.values()):.4f}  -cut {fmean(d):+.4f} [{lo:+.4f},{hi:+.4f}]",'PASS' if fmean(d)>=.25 else 'fail', f"{fmean(c)/1000:.2f} ms/tick" if c else '')
(R/'summary_eval.json').write_text(json.dumps(out,indent=1))
