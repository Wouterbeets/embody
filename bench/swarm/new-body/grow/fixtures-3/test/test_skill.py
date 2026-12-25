"""One skill alone, from planted feet before its fixture, in frozen practice kitchens. About a minute; exit code 0 is a pass.

    MUJOCO_GL=egl python test_skill.py BODY faucet|coffee [--known] [--cases 13.53,2.0] [--v]

BODY holds faucet.py, coffee.py, arms.py, spec.json. KITCHEN is new-body/kit/kitchen, SNAP a cache for frozen kitchens (0.5 GB each; the first run
fills it, 1 to 2 minutes per kitchen). The place given is the true one plus a random error of 2 cm, the stance is off by 1 cm and 1.4 degrees.
--known runs the saved failures instead: they may miss, and a change that turns one green is a gain. No exam or held-out kitchen is loaded.
"""
import argparse, json, math, os, subprocess, sys, time
os.environ.setdefault("OMP_NUM_THREADS", "1")
from multiprocessing import Pool
from pathlib import Path
import mujoco
import numpy as np

HERE, SNAP = Path(__file__).resolve().parent, Path(os.environ.get("SNAP", "/tmp/frozen-kitchens"))
FREE = {*range(1, 6), *range(7, 12), 13, 14, 16, 19, 20, 22, 25, 26, 28, 31, 32, 34, 37, 38, 40, 43, 44, 46, 49, 50, 52}
SKILLS = {"faucet": ("TurnOnSinkFaucet", "lever", "l"), "coffee": ("StartCoffeeMachine", "press", "r")}
CASES = json.loads((HERE / "skill_cases.json").read_text())      # [kitchen, seed]


def scene(task, kitchen):
    stem = SNAP / f"{task}-{kitchen}-777"
    if not stem.with_name(stem.name + ".npz").exists():
        SNAP.mkdir(parents=True, exist_ok=True)
        subprocess.run([sys.executable, str(HERE / "export_scene.py"), str(SNAP), task, str(kitchen)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return str(stem)


def place(f, spot, yaw, cls, plan, side, rng):
    """Feet planted at the stance, a little off, and out of any cabinet; what is far away cannot be touched and costs no time."""
    m, d, start, n = f.m, f.d, np.load(HERE / "start.npz"), rng.normal(0, 1, 3)
    x, y, h = cls.stance(plan, spot, yaw, side)
    x, y, h = x + 0.012 * n[0], y + 0.012 * n[1], h + 0.025 * n[2]
    c, s = math.cos((h - start["yaw"]) / 2), math.sin((h - start["yaw"]) / 2)
    qw, qx, qy, qz = start["quat"]
    d.qvel[:] = 0
    d.qpos[f.bq:f.bq + 7] = x, y, start["z"], c * qw - s * qz, c * qx - s * qy, c * qy + s * qx, c * qz + s * qw
    d.qpos[f.qa] = start["q"]
    f.was_down = False
    mujoco.mj_forward(m, d)
    far = np.linalg.norm(d.geom_xpos[:, :2] - 0.5 * (np.array((x, y)) + spot[:2]), axis=1) - m.geom_rbound > 0.95
    for g in np.flatnonzero(far & (m.geom_type != 0) & (m.geom_rbound > 0)):
        if not f.robot[m.geom_bodyid[g]]:
            m.geom_contype[g] = m.geom_conaffinity[g] = 0
    for _ in range(12):
        pairs = [(d.contact[i].dist, d.contact[i].geom) for i in range(d.ncon)]
        deep = [p for p, g in pairs if f.robot[m.geom_bodyid[g[0]]] != f.robot[m.geom_bodyid[g[1]]] and not any("floor" in m.geom(k).name for k in g)]
        if min(deep, default=0) > -0.002:
            break
        d.qpos[f.bq:f.bq + 2] -= 0.006 * np.array((math.cos(yaw), math.sin(yaw)))
        mujoco.mj_forward(m, d)
    f.spawn = d.qpos.copy()


def run(job):
    body, skill, kitchen, seed, seconds = job
    os.environ["G1_SPEC"] = body + "/spec.json"
    sys.path[:0] = [body, str(HERE)]
    import importlib
    from arms import Arms
    from frozen import Frozen
    task, plan, side = SKILLS[skill]
    cls = getattr(importlib.import_module(skill), skill.capitalize())
    f, rng, t0 = Frozen(scene(task, kitchen)), np.random.default_rng(77 * kitchen + seed), time.time()
    spot, yaw = f.target()[0] + rng.normal(0, 0.02 / math.sqrt(3), 3), f.faces()
    place(f, spot, yaw, cls, plan, side, rng)
    arms = Arms()
    hand, s, good = cls(arms, side), f.step(), 0
    arms.fingers[:] = 0
    arms.tick(s)
    hand.start(plan, spot, yaw, success=lambda: good > 0)
    while f.tick < seconds * 500 and f.hold < 500 and not f.falls and hand.status != "failed":
        good = good + 1 if s["task"]["success"] else 0
        hand.tick(s)
        f.apply(arms.tick(s))
        s = f.step()
    return {"kitchen": kitchen, "seed": seed, "held": f.hold >= 500, "s": round(f.tick * 0.002, 1), "falls": int(f.falls), "phase": hand.phase, "why": hand.why,
            **({} if f.hold >= 500 else hand.numbers()), "real_s": round(time.time() - t0)}, hand.log


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("body"); ap.add_argument("skill", choices=SKILLS); ap.add_argument("--known", action="store_true")
    ap.add_argument("--cases", help="kitchen.seed,..."); ap.add_argument("--seconds", type=float, default=22); ap.add_argument("--jobs", type=int, default=4); ap.add_argument("--v", action="store_true")
    a = ap.parse_args()
    cases = [tuple(map(int, c.split("."))) for c in a.cases.split(",")] if a.cases else CASES[a.skill]["known_failures" if a.known else "green"]
    assert all(k in FREE for k, _ in cases), "that kitchen is closed to practice"
    held = 0
    with Pool(min(a.jobs, len(cases)), maxtasksperchild=1) as pool:
        for r, log in pool.imap(run, [(os.path.abspath(a.body), a.skill, k, s, a.seconds) for k, s in cases], chunksize=1):
            held += r["held"]
            print("ok  " if r["held"] else "MISS", json.dumps(r, default=float), flush=True)
            for e in log if a.v else []:
                print("      ", json.dumps(e, default=float))
    print(f"{a.skill}: held {held} of {len(cases)}")
    sys.exit(0 if held == len(cases) or a.known else 1)
