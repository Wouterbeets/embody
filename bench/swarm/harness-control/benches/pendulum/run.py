#!/usr/bin/env python3
"""ONE command: run.py --hh <harness dir> --seeds 1-6 --links 2 --arm clock|exact1|exact10|gagK|disc|self [--flip 1500] [--mind none|repair] --out f.json"""
import argparse,json,os,shutil,subprocess,sys,time
from collections import Counter
from pathlib import Path
H=Path(__file__).resolve().parent;PY="/home/user/venv/bin/python"
def body(dst,links,cfg):
    dst.mkdir(parents=True,exist_ok=True)
    for f in ("ctl.so",):shutil.copy2(H/"body"/f,dst/f)
    shutil.copy2(H/"body"/f"plan{links}.bin",dst/"plan.bin");shutil.copy2(H/"body_src/propose.py",dst/"propose.py")
    (dst/"cfg.json").write_text(json.dumps(cfg))
def episode(a,seed):
    arm=a.arm;cfg={"bet":arm,"null":a.null,"boost":a.boost}
    if arm.startswith("gag"):cfg.update(bet="gag",k=int(arm[3:]))
    if arm.startswith("bal"):cfg.update(bet="bal",k=int(arm[3:]))
    if a.tol:cfg["tol"]=json.loads(a.tol)
    if a.tol1:cfg["tol1"]=a.tol1
    rd=Path(a.runs)/f"{Path(a.hh).name}{a.tol1 or ''}_L{a.links}_{arm}_{a.null}{'_boost' if a.boost else ''}_f{a.flip}_{a.mind}_s{seed}";shutil.rmtree(rd,ignore_errors=True)
    body(rd/"body",a.links,cfg)
    mind=[PY,str(H/"minds"/f"{a.mind}.py")];env={**os.environ,"PYTHONPATH":a.hh}
    cmd=[PY,"-m","hh","run",str(H/"world.py"),"--world-python",PY,"--world-ro","/home/user/embody:/home/user/embody","--dir",str(rd),"--json","--max-wakes",str(a.max_wakes)]
    for k,v in dict(LINKS=a.links,SEED=seed,STEPS=a.steps,FLIP_AT=a.flip,NULL=a.null).items():cmd+=["--world-env",f"{k}={v}"]
    t=time.time();r=subprocess.run(cmd+["--"]+mind,env=env,capture_output=True,text=True,timeout=900)
    s=next((json.loads(l.split("SUMMARY ",1)[1]) for l in r.stderr.splitlines() if "SUMMARY " in l),None)
    try:hh=json.loads(r.stdout[r.stdout.index("{"):])
    except Exception:hh={"err":r.stderr[-800:]}
    ev=[json.loads(l) for l in open(rd/"state/events.jsonl")];w=[e["payload"] for e in ev if e["name"]=="embody.wake"]
    hh.pop("run_dir",None)
    ticks=[(x["state"]["t"],x["wake"]) for x in w]
    pro=[e["payload"] for e in ev if e["name"] in("body.promoted","body.rejected")]
    out=dict(seed=seed,bench=s,hh=hh,wake_events=len(w),wake_kinds=dict(Counter(k for _,k in ticks)),first_wake_ticks=ticks[:12],
        wakes_before_flip=sum(t<=a.flip for t,_ in ticks) if a.flip>=0 else len(ticks),first_wake_after_flip=next((t-a.flip for t,_ in ticks if t>a.flip),None) if a.flip>=0 else None,
        gate=pro[:6],wall_s=round(time.time()-t,1),log_mb=round((rd/"state/events.jsonl").stat().st_size/1e6,2))
    if not a.keep:shutil.rmtree(rd,ignore_errors=True)
    return out
def main():
    p=argparse.ArgumentParser();A=p.add_argument
    A("--hh",default="/home/user/hypothesis-harness");A("--seeds",default="1-6");A("--links",type=int,default=2);A("--arm",default="clock")
    A("--null",default="zero");A("--boost",action="store_true");A("--flip",type=int,default=-1);A("--mind",default="none");A("--steps",type=int,default=3000)
    A("--max-wakes",type=int,default=3);A("--tol",default="");A("--tol1",type=float,default=0);A("--runs",default="/tmp/pend_runs");A("--keep",action="store_true");A("--out",default="");a=p.parse_args()
    lo,_,hi=a.seeds.partition("-");res=[episode(a,s) for s in range(int(lo),int(hi or lo)+1)]
    b=[r["bench"] or {} for r in res]
    agg=dict(hh=a.hh,links=a.links,arm=a.arm,null=a.null,boost=a.boost,flip=a.flip,mind=a.mind,steps=a.steps,seeds=a.seeds,solved=f"{sum(bool(x.get('solved')) for x in b)}/{len(b)}",
        recovered=f"{sum(bool(x.get('recovered')) for x in b)}/{len(b)}" if a.flip>=0 else None,wake_events=[r["wake_events"] for r in res],first_wake_after_flip=[r["first_wake_after_flip"] for r in res],
        wakes_before_flip=[r["wakes_before_flip"] for r in res],kept=[r["hh"].get("kept") for r in res],missed=[r["hh"].get("missed") for r in res],promotions=[r["hh"].get("promotions") for r in res],
        fresh_pct=[x.get("fresh_pct") for x in b],upright_s=[x.get("upright_s") for x in b],streak_s=[x.get("max_streak_s") for x in b],lat_p50_ms=[x.get("lat_p50_ms") for x in b],lat_p99_ms=[x.get("lat_p99_ms") for x in b])
    print(json.dumps(agg))
    if a.out:Path(a.out).write_text(json.dumps({"aggregate":agg,"episodes":res},indent=1))
main()
