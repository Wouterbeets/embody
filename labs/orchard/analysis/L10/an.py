"""usage: an.py STUDY_DIR DISCOVERY.json. Effects by regime, whole-seed bootstrap, guards, pass mark, ceilings."""
import json, random, statistics as st, sys
sys.path.insert(0, sys.argv[1]); import L10 as S
rows=json.load(open(sys.argv[2]))["rows"]; D={}
for x in rows:
    a,r,i=x["id"].split("/"); D.setdefault(a,{}).setdefault(r,[]).append(x)
def boot(groups,n=10000):
    rng=random.Random(10); v=sorted(st.mean(st.mean(rng.choices(g,k=len(g))) for g in groups) for _ in range(n)); return v[int(.025*n)],v[int(.975*n)]
class Oracle:
    def __init__(s,w): s.p=iter(w[0])
    def act(s,c): return next(s.p)>=S.BREAK_EVEN
    def learn(s,*a): pass
print("BASE AND CEILING (official seeds)")
for r in S.REGIMES:
    X=D["A"][r]; m=lambda k:st.mean(x["base"]["metrics"][k] for x in X)
    o=st.mean(S.summarise([S.play(w,Oracle(w)) for w in S.worlds(r,x["seed"])])["score"] for x in X)
    print(f"{r:22} base {st.mean(x['base']['score'] for x in X):.4f} oracle {o:.4f} withheld_good {m('withheld_good'):.3f} attempted_bad {m('attempted_bad'):.3f} misses {m('misses'):.0f} p10 {m('p10_episode_score'):.3f}")
print("PAIRED DELTAS")
for a in sorted(D):
    g=[[x["candidate"]["score"]-x["base"]["score"] for x in D[a][r]] for r in S.REGIMES]; al=sum(g,[]); lo,hi=boot(g)
    dm=lambda r,k:st.mean(x["candidate"]["metrics"][k]-x["base"]["metrics"][k] for x in D[a][r])
    G=[dm(r,"withheld_good") for r in S.REGIMES]; B=[dm(r,"attempted_bad") for r in S.REGIMES[1:]]
    chk={"mean>=.010":st.mean(al)>=.01,"ci>0":lo>0,"regime>=-.010":min(map(st.mean,g))>=-.01,"withheld_good":max(G)<=.03,"attempted_bad":max(B)<=.05,"eligible":a!="A"}
    print(f"{a} mean {st.mean(al):+.4f} [{lo:+.4f},{hi:+.4f}] W/L/T {sum(d>0 for d in al)}/{sum(d<0 for d in al)}/{sum(d==0 for d in al)}  "+"  PASS" if all(chk.values()) else f"{a} mean {st.mean(al):+.4f} [{lo:+.4f},{hi:+.4f}] W/L/T {sum(d>0 for d in al)}/{sum(d<0 for d in al)}/{sum(d==0 for d in al)}  fails: "+", ".join(k for k,v in chk.items() if not v))
    for r,q,gg,b in zip(S.REGIMES,g,G,[None]+B):
        l,h=boot([q]); print(f"    {r:22} {st.mean(q):+.4f} [{l:+.4f},{h:+.4f}] {sum(d>0 for d in q)}/{sum(d<0 for d in q)}/{sum(d==0 for d in q)}  withheld_good {gg:+.3f}  attempted_bad {'   n/a' if b is None else f'{b:+.3f}'}  misses {dm(r,'misses'):+.0f}  p10 {dm(r,'p10_episode_score'):+.4f}")
