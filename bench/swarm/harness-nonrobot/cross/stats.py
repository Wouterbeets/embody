"""Paired comparisons over evaluation seeds: mean difference, 95% bootstrap CI."""
import json,random,sys
from pathlib import Path
R=Path(__file__).parent
def boot(d,n=10000):
    r=random.Random(1); s=sorted(sum(r.choices(d,k=len(d)))/len(d) for _ in range(n)); return round(sum(d)/len(d),2),round(s[n//40],2),round(s[-n//40],2)
def col(p,k,key='seed'):
    d=json.load(open(p)); return {r[key]:r[k] for r in (d.get('runs') or d.get('rows'))}
def show(name,a,b): print(f"{name:52}",boot([a[s]-b[s] for s in sorted(a)]),"seeds",len(a))
A=R/'base/caus_smuggled.json'  # identical routes to published arm A
a=col(A,'U')
for v,f in(("base","visit"),("pick","visit_cal"),("pick","steered_cal"),("flight","perjob_cal")): show(f"causality {v}/{f} - breaker A",col(R/v/f'caus_{f}.json','U'),a)
ad=col(R/'base/field_rules.json','adaptive')
for v in("base","pick","flight"):
    for f in("rules","audit","trust_mind"): show(f"field {v}/{f} loss - adaptive (lower better)",col(R/v/f'field_{f}.json','loss'),ad)
for v in("pick","flight"):
    show(f"field {v}/trust_mind - base/trust_mind",col(R/v/'field_trust_mind.json','loss'),col(R/'base/field_trust_mind.json','loss'))
    show(f"secmon 5ms {v} - base",col(R/v/'sec_evidence.json','score'),col(R/'base/sec_evidence.json','score'))
