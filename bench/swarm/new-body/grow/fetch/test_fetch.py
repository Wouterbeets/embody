#!/usr/bin/env python3
"""The fetch alone, without walking: stand at its stance in the plain kitchen, tell it a place 2 cm off, watch every phase's contract.

    python test_fetch.py                     about a minute and a half on 4 cores: four grasps. Exit code 0: all pass
    python test_fetch.py --saved             the saved failures of saved_fetch.json as well
    python test_fetch.py --seeds 20-35 -v    others, with every log line

A pass: the thing ends in the sink, no fall, every hard phase kept, and at the end the body stands with both arms down.
BODY: the folder with fetch.py. SENSORS: the folder with plain_kitchen.py and g1_senses.py. Objects get RoboCasa's contacts, not the plain kitchen's softer ones.
"""
import argparse, json, math, os, sys, tempfile, time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
BODY = os.environ.get("BODY", str(HERE / "body"))
SENSORS = os.environ.get("SENSORS", "/mnt/project-files/swarm/sensors")
QUICK = (24, 25, 26, 34)                        # apple, can, carton, carton
BEFORE = float(os.environ.get("BEFORE", .24))        # m the robot stands before the edge; the walk may end 6 cm nearer
TOLD_OFF, SECONDS = 0.02, 32


def run(seed):
    for k, v in (("OMP_NUM_THREADS", "1"), ("OPENBLAS_NUM_THREADS", "1"), ("MUJOCO_GL", "egl")):
        os.environ.setdefault(k, v)
    sys.path[:0] = [BODY, SENSORS]
    import numpy as np
    import plain_kitchen as pk
    import robot_core as core
    import contract
    import fetch
    from reach import Fixture
    from stance import Stance
    rng, build = np.random.default_rng(seed + 1000), pk.build

    def beside(sd, target=None):
        m, sc = build(sd, target)
        x, y, _ = m.body("thing_0").pos
        sc["spawn"] = fetch.stance((x, y - sc["front"]), sc["sink"])[0] + rng.uniform(-.02, .02), sc["front"] - BEFORE - rng.uniform(0, .03)
        for i in range(m.ngeom):
            if (m.geom(i).name or "").startswith("thing"):
                m.geom_friction[i], m.geom_solimp[i][:3], m.geom_solref[i] = (.95, .3, .1), (.998, .998, .001), (.001, 1)
        return m, sc
    pk.build = beside
    w = pk.PlainKitchen(seed, ("tactile", "wrist"), supine=False, out_dir=tempfile.mkdtemp(dir="/dev/shm"))
    f = tempfile.mktemp(); w.spec(f); core.SPEC_PATHS = (f,)
    spec, body, sc = core.Spec(), core.Body(), w.scene
    fix, st, act, skill, cost, broken, least = Fixture(0.0, sc["front"], math.pi / 2), Stance(spec), None, None, [], [], 9.0
    watch = contract.Watch(fetch.PHASES)
    still = {"q": np.array(core.STAND)[12:], "tau": np.zeros(31), "kp": spec.kp[12:], "kd": spec.kd[12:]}
    for i in range(SECONDS * 500):
        state = w.step(act); s = body.read(state)
        if i < 400:
            act = st.command(s, still); continue
        if skill is None:
            p, a = fix.local(w.d.xpos[w.things[0]]), rng.uniform(0, 2 * math.pi)
            out = 1 if p[0] > sc["sink"][0] else -1
            skill = fetch.Fetch(fix, (p[0] + TOLD_OFF * math.cos(a), p[1] + TOLD_OFF * math.sin(a)), (sc["sink"][0] + out * .15, pk.SINK_IN - .10), pk.TOP, int(out > 0), spec)
        t = time.perf_counter(); act = skill.tick(SimpleNamespace(s=s, state=state, tell=lambda *a, **k: None)); cost.append(time.perf_counter() - t)
        least = min(least, s.margin)
        r = watch.tick(skill.phase, {"down": w.fallen, **skill.facts()})
        if r and not r["kept"] and not r["soft"]:
            broken.append(f"{r['phase']}: {r['why']}")
        if w.fallen or skill.done:
            break
    q, end = np.array(state["motors"]["q"]), fix.local(w.d.xpos[w.things[0]])
    off = {"l": np.abs(q[15:22] - fetch.HANG["l"]), "r": np.abs(q[22:29] - fetch.HANG["r"])}
    hangs = off[skill.side].max() < 0.15 and off[skill.other][:4].max() < 0.3      # the idle hand may lean against the cabinet
    for _ in range(400):                                # the sink's flag needs a moment after the drop
        if w.good: break
        w.step(act)
    r = {"seed": seed, "target": sc["target"], "sunk": bool(w.good), "status": skill.status, "why": skill.why, "tries": sum(e["what"] == "try" for e in skill.log), "falls": w.falls,
         "broken": broken, "stands": bool(state["body"]["pelvis_pos"][2] > 0.66), "hangs": bool(hangs), "seconds": round(i * .002, 1), "end": [round(float(v), 2) for v in end],
         "tick_ms": round(1e3 * float(np.mean(cost)), 2), "tick_ms_max": round(1e3 * max(cost), 1), "log": skill.log}
    r["margin"] = round(least, 3)                       # m the balance point stayed inside the feet, at worst; below 0 it is falling, whatever comes after
    r["ok"] = r["margin"] > -.03 and r["sunk"] and not r["falls"] and not broken and r["stands"] and r["hangs"]
    w.close()
    return r


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--seeds"); p.add_argument("--saved", action="store_true"); p.add_argument("-v", action="store_true"); p.add_argument("--jobs", type=int, default=4); p.add_argument("--out")
    a = p.parse_args()
    seeds = list(QUICK)
    if a.saved:
        seeds += [s for s in json.loads((HERE / "saved_fetch.json").read_text())["alone"] if s not in seeds]
    if a.seeds:
        seeds = []
        for part in a.seeds.split(","):
            lo, _, hi = part.partition("-")
            seeds += range(int(lo), int(hi or lo) + 1)
    with ProcessPoolExecutor(a.jobs) as pool:
        res = []
        for r in pool.map(run, seeds):
            log = r["log"]; res.append(r)
            print("ok  " if r["ok"] else "FAIL", {k: v for k, v in r.items() if k not in ("log", "ok")}, flush=True)
            for e in log if a.v else [e for e in log if e["what"] == "breach"]:
                print("      ", e)
    if a.out: Path(a.out).write_text(json.dumps(res, default=float, indent=1))
    print(f"{sum(r['ok'] for r in res)} of {len(res)} pass, first grasp {sum(r['ok'] and r['tries'] == 1 for r in res)}")
    sys.exit(not all(r["ok"] for r in res))
