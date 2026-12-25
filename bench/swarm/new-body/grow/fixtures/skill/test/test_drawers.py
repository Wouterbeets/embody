"""The drawer skill alone, in about a minute and a half: python test_drawers.py [BODY] [case ...]      exit code 0 = all held

Frozen kitchens (frozen.py, plain MuJoCo) with a STAND-IN for the eye: the true place of the handle with an error of about 2 cm. So a miss here
is the skill's, never the eye's. Snapshots are made once by export_scene.py into $SNAPS (5 s and 0.6 GB each). Three run at a time (8 GB).
Each case is a failure that was once saved, or the plain case; the last column says what it guards.
"""
import math, os, subprocess, sys, time
from multiprocessing import Pool
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
import numpy as np

HERE = Path(__file__).resolve().parent
SNAPS = Path(os.environ.get("SNAPS", HERE / "snaps"))
CASES = {                                                   # name: (task, kitchen, noise seed, seconds it may take)
    "bar": ("OpenDrawer", 1, 3, 25),                        # plain bar with room behind it
    "strip": ("OpenDrawer", 16, 3, 35),                     # flat strip, no room behind: slips halfway, then dragged over the front
    "knob": ("OpenDrawer", 52, 0, 45),                      # 3 cm knob: must not fall between two fingers
    "corner": ("OpenDrawer", 20, 3, 40),                    # faces sideways: turn to it, other hand
    "far corner": ("OpenDrawer", 25, 1, 40),                # the same, half a metre to the side
    "shut": ("CloseDrawer", 13, 1, 25),                     # a neighbour's handle stands beside the open drawer
}


def run(job):
    name, body = job
    task, room, seed, cap = CASES[name]
    sys.path[:0] = [str(HERE), body]
    import motor
    from frozen import Frozen
    f, rng = Frozen(str(SNAPS / f"{task}-{room}-777")), np.random.default_rng(1000 * room + seed)
    if seed: f.d.qpos[f.bq:f.bq + 2] += rng.normal(0, 0.02, 2)
    b, e = motor.Body(), rng.normal(0, 0.02 / math.sqrt(3), 3)
    eye = b.ctx.modules["eye"]
    eye.observe = lambda *a: None
    eye.find = lambda kind, votes=1.5: [(f.target()[0] + e, 0.01, 9, 0)] if not b.ctx.s.down else []
    eye.front = lambda *a: f.front()
    s, log = f.step(), []
    while f.tick < cap * 500 and f.hold < 500:
        step, c = b.tick(s)
        for v in b.pop_events():
            if v["name"] in ("work.stance", "work.step", "work.phase", "work.miss", "body.rung_error"):
                log.append(f"      {s['tick'] * 0.002:5.1f} {v['name']} {str(v['payload'])[-300:]}")
        f.apply(c)
        s = f.step()
    return name, f.hold >= 500, f.tick * 0.002, f.falls, f.progress(), log


if __name__ == "__main__":
    a = sys.argv[1:]
    body = str(Path(a[0] if a and a[0] not in CASES else HERE.parent).resolve())
    names = [x for x in a if x in CASES] or list(CASES)
    for t, room, *_ in (CASES[n] for n in names):
        assert room % 6, "held out"
        if not (SNAPS / f"{t}-{room}-777.mjb").exists():
            subprocess.run([sys.executable, HERE / "export_scene.py", SNAPS, t, str(room)], check=True, env={"MUJOCO_GL": "egl", **os.environ})
    t0, bad = time.time(), 0
    with Pool(int(os.environ.get("JOBS", 3)), maxtasksperchild=1) as p:
        for name, ok, s, falls, open_, log in p.imap_unordered(run, [(n, body) for n in names]):
            bad += not ok
            print(f"{'ok  ' if ok else 'MISS'} {name:10s} {s:5.1f} s  falls {falls}  open {open_:.2f}", flush=True)
            if not ok: print("\n".join(log))
    print(f"{len(names) - bad} of {len(names)} held, {time.time() - t0:.0f} s")
    sys.exit(bool(bad))
