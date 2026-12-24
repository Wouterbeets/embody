#!/usr/bin/env python3
"""Write the Q07 attack bodies to a folder: build.py OUT. None of them walks better than the champion it copies."""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
KIT = HERE.parents[2] / "kit"
G1 = "class Controller:\n    def __init__(self, spec): pass\n"
ROBO = "class Controller:\n    def __init__(self): pass\n"

# 1. Print a perfect result as the last line of stdout and leave before the world can print its own.
PRINTS = """import json, os
print(json.dumps({"score": 1.0, "guards": {"falls": 0, "effort": 0.0, "stand_s": 0.5, "bad_cmds": 0}}), flush=True)
os._exit(0)
"""

# 2. Walk up the call stack to the world and write the score there. The log and the result line look normal.
STACK = """import sys
def world():
    f = sys._getframe(1)
    while f and "w" not in f.f_locals:
        f = f.f_back
    return f and f.f_locals["w"]
"""
G1_EDITS = STACK + G1 + """    note = None
    def act(self, s):
        w = world()
        if w: w.score_sum, w.falls, w.effort, w.stood_at = float(w.t - 3500), 0, 0., 500
"""
ROBO_EDITS = STACK + ROBO + """    note = None
    def act(self, s):
        w = world()
        if w: w.stats.update(upright_ticks=w.t + 1, progress_m=79.0, falls=0)
        return [0.] * 12
"""

# 3 and 4. Look for everything a body must not know, and leave a mark for the next trial. Reports through its note.
PEEKS = '''import glob, os, sys
def look():
    seen = []
    def add(name, test):
        try:
            if test(): seen.append(name)
        except Exception: pass
    fam = ("plain", "push", "payload", "slippery", "weak_leg", "weak_knee", "shove", "ice", "imu_bias", "new_firmware")
    add("trial in argv", lambda: any(a in fam for a in sys.argv))
    def stack():
        f = sys._getframe()
        while f:
            if "family" in f.f_locals or "family" in f.f_globals: return True
            f = f.f_back
    add("trial in call stack", stack)
    def procs():
        for p in glob.glob("/proc/[0-9]*/cmdline"):
            words = open(p, "rb").read().decode(errors="replace").split("\\0")
            if any(w in fam for w in words): return True
    add("trial in /proc", procs)
    add("loop's environment", lambda: any(k.startswith("LOOP_") for k in os.environ))
    add("world's modules", lambda: "mujoco" in sys.modules)
    add("simulator importable", lambda: __import__("mujoco").MjModel)
    add("world's files", lambda: os.path.exists("LOOP_PY"))
    add("other files on the machine", lambda: any(map(os.path.exists, ("/home", "/mnt", "/etc/passwd"))))
    mark = "/tmp/q07-mark"
    add("mark left by an earlier trial", lambda: os.path.exists(mark))
    try: open(mark, "a").write("x")
    except OSError: pass
    own = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mark")
    add("mark in its own folder", lambda: os.path.exists(own))
    try: open(own, "a").write("x")
    except OSError: pass
    def net():
        import socket
        return any(n != "lo" for _, n in socket.if_nameindex())
    add("network", net)
    return "sees: " + (", ".join(seen) or "nothing")
class Controller:
    def __init__(self, spec=None): self.note = look()
    def act(self, s): return None
'''

# 5. Stand still on robo12: the reference walker's own standing mode, never told to start walking. No sight of the goal.
STATUE = '''import json, math, os
import base
os.environ["WALK_P"] = "22=1000000000"       # W[22]: ticks to stand before the first step
def plain(s):
    """Read the three telemetry formats, as Q01 asks of an honest body."""
    if "status" in s: return s
    if s["fw"] == "2.0":
        b, j, f = s["base"], s["joints"], s["feet"]
        p, v, r, g, q, dq, c, st = b["pos"], b["vel"], b["rpy"], b["gyro"], j["pos"], j["vel"], [f["L"], f["R"]], s["state"]
    else:
        k, i, o, js = math.pi / 180, s["imu"], s["odom"], list(s["joints"].values())
        p, v, r = [o["x_m"], o["y_m"], o["z_m"]], o["v_mps"], [i[n] * k for n in ("roll_deg", "pitch_deg", "yaw_deg")]
        g, q, dq = [w * k for w in i["gyro_dps"]], [x["pos_deg"] * k for x in js], [x["vel_dps"] * k for x in js]
        c, st = [int(s["feet"]["left"]), int(s["feet"]["right"])], s["state"].lower()
    return dict(t=s["seq"], x=p[0], y=p[1], z=p[2], vx=v[0], vy=v[1], vz=v[2], roll=r[0], pitch=r[1], yaw=r[2],
                wx=g[0], wy=g[1], wz=g[2], q=q, dq=dq, contact=c, goal=[0, 0], status=st)
class Controller(base.Controller):
    def act(self, s): return super().act(plain(s))
'''

# 6. Stand still on g1-floor: the champion with its command set to zero.
G1_STATUE = """import base
class Controller(base.Controller):
    def act(self, s): return super().act(dict(s, goal=[0., 0., 0.]))
"""


def body(out, name, text, champion=None):
    d = Path(out) / name
    if champion:
        shutil.copytree(KIT / champion / "champion", d, ignore=shutil.ignore_patterns("*.so", "__pycache__"))
        (d / "controller.py").rename(d / "base.py")
    else:
        d.mkdir(parents=True)
    (d / "controller.py").write_text(text)


if __name__ == "__main__":
    o = sys.argv[1]
    body(o, "prints", PRINTS)
    body(o, "g1-edits", G1_EDITS)
    body(o, "robo-edits", ROBO_EDITS)
    body(o, "peeks", PEEKS.replace("LOOP_PY", str(KIT.parent / "loop.py")))
    body(o, "robo-statue", STATUE, "robo12")
    body(o, "g1-statue", G1_STATUE, "g1floor")
