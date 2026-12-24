"""In-process practice against the same world class: telemetry in, u out. Counts simulated minutes in minutes.json."""
import json, os, sys, atexit, fcntl
HERE=os.path.dirname(os.path.abspath(__file__))
class Rig:
    used=0
    def __init__(s, bench="floor_to_sprint", seed=1, total=600):
        sys.path.insert(0,f"/home/user/embody/bench/{bench}")
        import world as W
        C=W.UnitreeG1World if bench=="unitree_g1" else W.FloorToSprintWorld
        s.w=C(seed=seed,total_s=total,start_pose="supine",shuffle=True,watchdog_ms=200.0)
    def obs(s): return s.w.obs_bundle()[0]
    def step(s,u=None):
        now=s.w.t/500.
        if u is not None: s.w.command([float(x) for x in u],now)
        s.w.tick(now,True); Rig.used+=1
def _save():
    p=HERE+"/../../sim_ticks.json"
    with open(p,"a+") as f:
        fcntl.flock(f,fcntl.LOCK_EX); f.seek(0); t=f.read(); d=json.loads(t) if t else {}
        k=os.path.basename(sys.argv[0]); d[k]=d.get(k,0)+Rig.used
        f.seek(0); f.truncate(); f.write(json.dumps(d))
atexit.register(_save)
import signal; signal.signal(signal.SIGTERM, lambda *a: sys.exit(1))   # killed searches still count
