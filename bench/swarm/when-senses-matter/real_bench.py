"""The same question on a benchmark and bodies that were not made for it: ../fine-motor's frozen bodies, with joints that read less than perfectly.

    . ~/fm/v312/bin/activate
    python real_bench.py TASK WANDER_RAD FIRST_SEED EPISODES OUT.json      plays without and with touch, clean and rough joints

Physics is untouched. Rough: every finger angle the body reads wanders by WANDER_RAD rms, and the wrist force by 1 N per 0.02 rad, forgotten after about half a second.
With BAR set in the environment the iPad body is ipad_fair.py, which is told how rough its joints are.
"""
import json
import os
import sys
from multiprocessing import get_context
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "fine-motor/kit"))
import numpy as np
import run
import worlds


def roughen(size):
    begin, look = worlds.DexJoCo.begin, worlds.DexJoCo.look

    def rough_begin(self, seed):
        self.shake = np.random.default_rng([seed, 99])          # own stream: the same wander with and without touch
        self.wander = {s: self.shake.normal(size=19) for s in ("R", "L")}
        return begin(self, seed)

    def rough_look(self, raw):
        obs, keep = look(self, raw), np.exp(-self.dt / .5)
        for s, w in self.wander.items():
            w[:] = keep * w + np.sqrt(1 - keep**2) * self.shake.normal(size=19)
            if s in obs:
                obs[s]["fingers"] = obs[s]["fingers"] + size * w[:16]
                obs[s]["wrist_force"] = obs[s]["wrist_force"] + size * 50 * w[16:]
        return obs

    worlds.DexJoCo.begin, worlds.DexJoCo.look = rough_begin, rough_look


def play(job):
    task, size, touch, seed = job
    if size:
        roughen(size)           # each job has its own process, so clean ones stay clean
    os.environ["ROUGH"] = str(size)
    fair = HERE / "ipad_fair.py"
    r = run.episode((str(fair if task == "bimanual_unlock_ipad" and "BAR" in os.environ else HERE.parent / "fine-motor" / task / "body.py"), task, {"eyes": "camera", "touch": touch}, seed, None))
    return dict(seed=seed, rough=size, touch=touch, success=r["success"], error=r["error"], steps=r["steps"])


if __name__ == "__main__":
    task, size, first, n, out = sys.argv[1], float(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
    jobs = [(task, s, t, seed) for seed in range(first, first + n) for s in (0., size) for t in (False, True)]
    with get_context("spawn").Pool(os.cpu_count(), maxtasksperchild=1) as pool:
        rows = pool.map(play, jobs, chunksize=1)
    Path(out).write_text(json.dumps(rows, indent=0))
    won = {(s, t): np.array([r["success"] for r in rows if r["rough"] == s and r["touch"] == t], float) for s in (0., size) for t in (False, True)}
    for (s, t), w in won.items():
        print(f"{task} joints {'rough' if s else 'clean'} {'touch' if t else 'no touch':8s} {w.sum():.0f} of {n}")
    pick = np.random.default_rng(0).integers(0, n, (10000, n))
    for label, x in (("touch gain, clean", won[0., True] - won[0., False]), ("touch gain, rough", won[size, True] - won[size, False]),
                     ("difference", won[size, True] - won[size, False] - won[0., True] + won[0., False])):
        lo, hi = np.percentile(x[pick].mean(1), (2.5, 97.5))
        print(f"{label:20s} {100*x.mean():+.0f} [{100*lo:+.0f}, {100*hi:+.0f}]")
    print("errors", sum(bool(r["error"]) for r in rows))
