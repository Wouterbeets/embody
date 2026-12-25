"""feed logged states to a copy of the body; print its events and the servo's view. replay.py RUN BODY [FROM] [TO] [STEP]"""
import sys,json,os,struct,zlib,base64,time
from pathlib import Path
run,body=sys.argv[1:3]; A=float(sys.argv[3]) if len(sys.argv)>3 else 0; B=float(sys.argv[4]) if len(sys.argv)>4 else 1e9; ST=float(sys.argv[5]) if len(sys.argv)>5 else .1
T=Path(f"/tmp/replay{os.getpid()}"); T.mkdir()
(T/"spec.json").write_text((Path(body)/"spec.json").read_text())
f=(T/"r.bin").open("wb+"); f.write(b"\0"*(64+320*240*3)); f.flush(); os.environ["RETINA_PATH"]=str(T/"r.bin")
sys.path.insert(0,str(Path(body)/"champion"))
import robot_core; robot_core.SPEC_PATHS=(str(T/"spec.json"),)
from motor import Body
import tasks
# force the strategy the real body took (its trust table is not in the log)
RAN=[]
for _l in open(run+"/state/events.jsonl"):
    if '"tries"' in _l[:0] or '"note"' not in _l: continue
    _p=json.loads(_l)["payload"]
    if not isinstance(_p,dict) or "state" not in _p: continue
    _n=(((_p.get("bet") or {}).get("act") or _p.get("steer") or {}) or {}).get("note")
    if _n: RAN.append((_p["state"]["t"],_n["bet"]))
IDS={s["id"] for pool in tasks.load().values() for s in pool}
RAN=[r for r in RAN if r[1] in IDS]; NOW=[0.0]; _tasks_settle=tasks.SETTLE
_old=tasks.TaskRung._choose
def _choose(self):
    nxt=next((i for t,i in RAN if t>=NOW[0]-.05),None)
    c=next((s for s in self.pool[self.name] if s["id"]==nxt),None)
    return c or _old(self)
tasks.TaskRung._choose=_choose
b=Body(); HDR="<IIQIIIIQ24s"; last=-9; since=0; time.sleep(1)
r3=lambda v:[round(c,3) for c in v]
for line in open(run+"/state/events.jsonl"):
    p=json.loads(line)["payload"]
    if not isinstance(p,dict) or "state" not in p: continue
    s=p["state"]; t=s["t"]
    if t>B: break
    NOW[0]=t
    if t<float(os.environ.get("START",0)): continue
    if "frame" in s:
        rgb=zlib.decompress(base64.b64decode(s.pop("frame"))); seq=s["retina"]["seq"]
        h=lambda q: struct.pack(HDR,0x41544552,1,q,320,240,3,0,s["tick"]*2,b"\0"*24)
        f.seek(0); f.write(h(seq|1<<63)+rgb); f.flush(); f.seek(0); f.write(h(seq)); f.flush(); since=0
    since+=1
    if since==15: time.sleep(.03)
    b.observe(s); _ta=b.ctx.modules["task"]                          # begin attempts exactly when the real body did
    _due=[r for r in RAN if abs(r[0]-t)<.0011]
    if _due and _ta.acting is None and _ta.frame is not None:
        _ta.choice=next((x for x in _ta.pool[_ta.name] if x["id"]==_due[0][1]),None); _ta.leaving=None; _ta.phase="APPROACH"; _ta._begin(_ta.choice,s)
    elif _ta.acting is None: _ta.quiet=min(_ta.quiet,_tasks_settle-1)
    step=b.loop.tick(s,b.propose); b.after_step(step)
    for e in b.pop_events(): 
        if t>=A: print(f"{t:8.3f} EV {json.dumps(e)[:700]}")
    ta=b.ctx.modules["task"]
    if t>=A and t-last>=ST:
        last=t; d=s["derived"]; sv=ta.servo
        if ta.acting or ta.leaving:
            print(f"{t:7.2f} {ta.acting or 'withdraw'} seg{sv.i} t{sv.t:.2f} meas{r3(sv.meas)} want{r3([a+c for a,c in zip(sv.p_ref,sv.offset)]) if sv.p_ref else None} F{[round(x,1) for x in sv.force]} err{sv.err:.3f} give{r3(sv.give)} mgn{d['margin']:.3f} dyaw{d['yaw']-getattr(ta,'yaw0',0):.2f} pel{r3((ta.frame or sv.frame).into(s['body']['pelvis_pos']))}")
        elif int(t/ST)%10==0:
            print(f"{t:7.2f} {ta.phase} frame{ta._frame_list()} doubt{ta.doubt:.3f} pel{r3(s['body']['pelvis_pos'])} yaw{d['yaw']:.2f} goal{b.ctx.bus.goal}")
            for k in d.get("tracks",()):
                if k["cls"] in("faucet","spout","sink"): print("       ",k)
import shutil; shutil.rmtree(T); os._exit(0)
