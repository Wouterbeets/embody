#!/usr/bin/env python3
"""Primitive probes. Usage: PYTHONPATH=<version dir> python3 probe.py  -> JSON lines, one per primitive."""
import json, os, random, statistics, sys, tempfile, textwrap, time
from pathlib import Path
from hh.embody import Loop
from hh.runner import RunConfig, run_harness

def out(name, verdict, **kw): print(json.dumps({"probe": name, "verdict": verdict, **kw}), flush=True)

def harness(world, mind, **kw):
    tmp = Path(kw.pop("tmp", None) or tempfile.mkdtemp()); 
    (tmp/"world.py").write_text(textwrap.dedent(world))
    (tmp/"mind.py").write_text("import json,os,time\nfrom pathlib import Path\nwork=Path(os.environ['HH_WORK'])\nwake=json.loads(Path(os.environ['HH_WAKE_FILE']).read_text())\n"+textwrap.dedent(mind))
    o = dict(use_bwrap=False, quiet=True, mind_timeout_s=20, reflex_timeout_s=2); o.update(kw)
    if os.environ.get("LIVE")=="1": o["live"]=True
    t=time.time(); s = run_harness(RunConfig(world=tmp/"world.py", mind_cmd=[sys.executable, str(tmp/"mind.py")], run_dir=tmp/"run", **o)); s["wall"]=round(time.time()-t,2)
    ev=[json.loads(l) for l in open(tmp/"run/state/events.jsonl")]
    return s, ev

# 1 exact-match expect against a noisy sensor, with a PERFECT model
def expect_exact():
    r=random.Random(0); L=Loop(); x=0.0; hit=miss=0
    for t in range(2000):
        s={"t":t,"x":round(x+r.gauss(0,.004),4)}
        st=L.tick(s, lambda s: {"m":{"act":1,"expect":{"x":round(x+.01,4)}}})
        if st["result"]: hit+=st["result"]["kept"]; miss+=not st["result"]["kept"]
        x+=.01
    out("expect:exact on noisy float (perfect model)", "FAIL" if hit/(hit+miss)<.5 else "ok", hit_rate=round(hit/(hit+miss),4), noise_sd=.004, rounding=1e-4)
# 2 a maintenance goal ("stay upright") whose expectation already holds
def maintain():
    L=Loop(); w=0; acts=0
    for t in range(100):
        st=L.tick({"t":t,"upright":True}, lambda s: {"hold":{"act":[.1],"expect":{"upright":True}}}); w+=st["wake"]=="empty"; acts+=st["bet"] is not None
    out("expect:already-true goal (maintenance)", "FAIL" if w>50 else "ok", empty_wakes=w, acts=acts, ticks=100, workaround="pin the clock: expect {t: t+1, upright: true}")
# 3 within gags the actuator
def within():
    L=Loop(); acts=0
    for t in range(100):
        st=L.tick({"t":t}, lambda s: {"m":{"act":s["t"],"expect":{"t":s["t"]//10*10+10},"within":10}}); acts+=st["bet"] is not None
    out("within:actuation while a bet is open", "FAIL" if acts<50 else "ok", acts=acts, ticks=100)
def until_void():
    L=Loop(); p=lambda s:{"m":{"act":1,"expect":{"done":True},"within":50,"until":{"fell":True},"void":{"reset":True}}}
    L.tick({"done":False},p); a=L.tick({"done":False,"fell":True},p); ok1=a["result"] and not a["result"]["kept"] and a["wake"]=="miss"
    L=Loop(); L.tick({"done":False},p); a=L.tick({"done":False,"reset":True},p); ok2=a["result"] is None and L.score["m"]==[1,1]
    out("until / void (exact flags)", "ok" if ok1 and ok2 else "FAIL", until_ends_early=bool(ok1), void_unscored=bool(ok2))
    L=Loop(); q=lambda s:{"m":{"act":1,"expect":{"done":True},"within":50,"until":{"pitch":.5}}}
    L.tick({"done":False,"pitch":0.},q); a=L.tick({"done":False,"pitch":.73},q)
    out("until on a threshold (pitch crosses .5)", "FAIL" if a["result"] is None else "ok")
# 4 lifetime Laplace after drift
def laplace():
    res={}
    for n in (100,1000,10000):
        L=Loop(); t=0
        def p(s): return {"A":{"act":"A","expect":{"t":s["t"]+1,"ok":True}},"B":{"act":"B","expect":{"t":s["t"]+1,"ok":True},"want":.9}}
        prev=None; since=None
        for t in range(n*3+50):
            good="A" if t<n else "B"
            s={"t":t,"ok":prev is None or prev==(("A" if t-1<n else "B"))}
            b=L.tick(s,p)["bet"]; prev=b["id"]
            if t>=n and prev=="B": since=t-n; break
        res[n]=since
    out("Laplace score: ticks of failure before switching after a flip", "FAIL" if (res[10000] or 1e9)>500 else "ok", by_history=res)
# 5 wake on miss with an honest 99% hypothesis
def nested():
    L=Loop(); st=None
    for t in range(3): st=L.tick({"t":t,"imu":{"rpy":[.1,0,0]}}, lambda s:{"m":{"act":1,"expect":{"t":s["t"]+1,"imu.rpy.0":{"min":0,"max":.2}}}})
    out("expect on a nested sensor (imu.rpy.0)", "ok" if st["result"]["kept"] else "FAIL", kept=st["result"]["kept"])
def wake_noise():
    r=random.Random(1); L=Loop(); w=0; ok=True
    for t in range(5000):
        st=L.tick({"t":t,"ok":ok}, lambda s:{"m":{"act":1,"expect":{"t":s["t"]+1,"ok":True},"odds":.98}}); w+=st["wake"]=="miss"; ok=r.random()<.99
    # and detection delay when it really breaks
    d=None
    for k in range(200):
        st=L.tick({"t":5000+k,"ok":False}, lambda s:{"m":{"act":1,"expect":{"t":s["t"]+1,"ok":True},"odds":.98}})
        if st["wake"]=="miss": d=k; break
    out("wake on miss: false wakes for a true 99% hypothesis", "FAIL" if w>5 else "ok", false_wakes=w, bets=5000, ticks_to_wake_when_broken=d)
W="""
import json,sys,time
n=0
print(json.dumps({"n":0}),flush=True)
for line in sys.stdin:
    n+=1
    if n>%d: break
    print(json.dumps({"n":n}),flush=True)
"""
GOOD="def propose(s): return {'m':{'act':1,'expect':{'n':s['n']+1}}}"
def gate():
    s,ev=harness(W%30, f"""(work/'propose.py').write_text("def propose(s):\\n    if s['n']==6: return 1/0\\n    return {{'m':{{'act':1,'expect':{{'n':s['n']+1}}}}}}\\n") if wake['wake']==1 else (work/'propose.py').write_text({GOOD!r})""")
    errs=[e for e in ev if e['name']=='embody.wake' and e['payload'].get('error')]
    out("gate: dry run on the waking state only", "note", promoted_reflex_later_crashed=len(errs), wakes=s["wakes"])
    s,ev=harness(W%6, "(work/'propose.py').write_text('while True: pass') ", max_wakes=1)
    out("gate: edit that loops forever", "ok" if s["rejections"]==1 else "FAIL", rejections=s["rejections"], wall_s=s["wall"])
    s,ev=harness(W%12, """
n=wake['wake']; (work/'helper.py').write_text(f'V={n}'); (work/'propose.py').write_text("import helper\\ndef propose(s): return {'m':{'act':helper.V,'expect':{'n':s['n']+1 if s['n']!=5 else -1}}}\\n"+"#"*n)""", max_wakes=2)
    acts=[e['payload']['bet']['act'] for e in ev if e['name'].startswith('embody.') and e['payload'].get('bet')]
    out("gate: changed helper module goes live after promotion", "ok" if acts[-1]==2 else "FAIL", last_act=acts[-1])
def restart():
    tmp=tempfile.mkdtemp(); m=f"(work/'propose.py').write_text({GOOD!r})"
    s,_=harness(W%20,m,tmp=tmp,max_steps=8); s2,ev=harness(W%20,m,tmp=tmp,max_steps=8)
    out("log replay: bet left open by the last run is judged against a new world", "FAIL" if s2["missed"] else "ok", spurious_misses=s2["missed"])
    L=Loop(); L.replay(open(tmp+"/run/state/events.jsonl")); same={k:list(v) for k,v in L.score.items()}==s2["scores"]
    out("log replay: scores rebuilt identically", "ok" if same else "FAIL")
RT="""
import json,sys,time,select,os
os.set_blocking(0,False); t0=time.perf_counter(); lat=[]; got=0; buf=b""; sent={}; N=int(os.environ.get("N","3000"))
last=0; gap=0; first=None
for n in range(N):
    print(json.dumps({"n":n,"q":[.12345]*29,"dq":[.12345]*29,"tau":[1.234]*29}),flush=True); sent[n]=time.perf_counter()
    end=t0+(n+1)*.002; hit=False
    first_poll=True
    while (rem:=end-time.perf_counter())>0 or first_poll:
        first_poll=False
        if select.select([0],[],[],max(0,rem))[0]:
            c=os.read(0,1<<20)
            if not c: break
            *ls,buf=(buf+c).split(b"\\n")
            for l in ls:
                a=json.loads(l)
                if a: hit=True; first=n if first is None else first; lat.append((time.perf_counter()-sent[a["n"]])*1e6)
    if hit: got+=1; last=n
    elif first is not None: gap=max(gap,n-last)
L=sorted(lat) or [0]
json.dump({"ticks":N,"ticks_with_fresh_act":got,"first_act_tick":first,"longest_gap_ticks":gap,"lat_us_p50":round(L[len(L)//2]),"lat_us_p99":round(L[int(len(L)*.99)])},open(os.environ["OUT"],"w"))
"""
def realtime():
    o=tempfile.mktemp(); P="def propose(s): return {'m':{'act':{'n':s['n'],'u':s['q']},'expect':{'n':s['n']+1 if s['n']!=1500 else -5}}}"
    s,ev=harness(RT, f"time.sleep(0.05 if wake['wake']==1 else 2.0); (work/'propose.py').write_text({P!r}+'#'*wake['wake'])", world_env=(("OUT",o),("N","4000")))
    r=json.load(open(o)); r.update(wakes=s["wakes"],missed=s["missed"])
    out("500 Hz wall-clock world: 2 s mind wake at tick 1500", "FAIL" if r["longest_gap_ticks"]>50 else "ok", **r)
if __name__=="__main__":
    for f in [f for f in (expect_exact,maintain,within,until_void,laplace,wake_noise,nested,gate,restart,realtime) if not sys.argv[1:] or f.__name__ in sys.argv[1:]]:
        try: f()
        except Exception as e: out(f.__name__,"CRASH",error=f"{type(e).__name__}: {e}"[:300])
