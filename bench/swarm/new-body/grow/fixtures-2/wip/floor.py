"""From the floor to a 500-tick hold in saved kitchens. floor.py OpenCabinet 1,2 --seed 0 --err .02 --cap 60"""
import argparse, sys, time, math, numpy as np
sys.path[:0] = ["/home/user/f2/up", "/home/user/f2/work"]
import os; os.environ["G1_SPEC"] = "/home/user/f2/up/spec.json"
from bench import *
import walkup
ap = argparse.ArgumentParser(); ap.add_argument("task"); ap.add_argument("kitchen", type=int); ap.add_argument("--seed", type=int, default=0); ap.add_argument("--err", type=float, default=.02)
ap.add_argument("--cap", type=float, default=60); ap.add_argument("--trace", type=int, default=0); ap.add_argument("--pic", type=int, default=0); ap.add_argument("-v", action="store_true")
a = ap.parse_args(); L = a.kitchen; assert L % 6, "held out"
s = Scene(a.task, L); rng = np.random.default_rng(1000 * L + a.seed); st = s.state()
if a.seed: s.d.qpos[s.bq:s.bq + 2] += rng.normal(0, .02, 2); mujoco.mj_forward(s.m, s.d); st = s.state()
if a.task == "OpenCabinet":
    h = door_info(s); f = overhead.Frame(*np.mean([k["p"] for k in h], 0)[:2], h[0]["yaw"])
    q = s.d.qpos.copy(); s.d.qpos[s.bq:s.bq + 2] += 50; mujoco.mj_forward(s.m, s.d); cf = counter_front(s, f, 0); s.d.qpos[:] = q; mujoco.mj_forward(s.m, s.d)
    def eye(state):
        e = rng.normal(0, a.err / math.sqrt(3), 3)
        return {"handles": [k["p"] + e for k in h], "yaw": f.yaw, "hinge": h[0]["hinge"], "counter": -cf + rng.normal(0, .01)}
    skill = overhead.OpenCabinet
else:
    import microwave; eye, skill = microwave.standin(s, a.task, rng, a.err)
import os, overhead  # FKEY: constants to try
for kv in os.environ.get('FKEY','').split(): setattr(overhead.Steady if kv.split('=')[0] in ('SOFT','TOP','KNEE','NULL','LIFT','OVER','FREE','HEEL') else overhead.OpenCabinet if kv.split('=')[0] in ('CLEAR','NEAR','SIDE','SPLIT') else overhead.OpenLeaves, kv.split('=')[0], float(kv.split('=')[1]))
b = walkup.Body(eye, skill); cost, worst, t0 = 0., 0., time.time()
while s.tick < a.cap * 500 and s.best < 500:
    t = time.perf_counter(); c = b.tick(st); dt = time.perf_counter() - t; cost += dt; worst = max(worst, dt)
    s.command(c); st = s.step()
    if a.trace and s.tick % a.trace == 0: print(s.tick, b.mode, np.round(st["body"]["pelvis_pos"], 2), np.round(s.doors_open(), 2), flush=True)
    if a.pic and s.tick % a.pic == 0: s.picture(f"/tmp/f{L}_{s.tick}.png", eye=(-0.8, -1.6, 1.8), at=(0, 0.3, 1.0))
print(f"{a.task} K{L} seed {a.seed} held {s.best >= 500} t {s.tick*.002:.1f} tries {b.tries} falls {s.falls} bad {s.bad} open {np.round(s.doors_open(), 2)} ms {1e3*cost/s.tick:.2f}")
if a.v:
    for e in b.log: print("   ", str(e)[:900])
    if b.mode == "act": print("    now", b.run.log)
