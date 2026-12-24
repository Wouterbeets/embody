"""Bar 1: the hand reaches random points over a counter within 1 cm without falling.  python bench_reach.py [--n 30] [--seed 0]"""
import argparse, json, time
import numpy as np
import scene
import arms

ap = argparse.ArgumentParser()
ap.add_argument("--n", type=int, default=30)
ap.add_argument("--seed", type=int, default=0)
ap.add_argument("--out")
ap.add_argument("--box", type=float, nargs=6, default=(0.05, 0.30, -0.10, 0.35, 0.10, 0.40), help="behind the front edge, outward of the middle, above the top: lo hi each")
o = ap.parse_args()
rng = np.random.default_rng(o.seed)
w = scene.Counter()
s = w.reset()
a, clock = arms.Arms(), []


def run(ticks, until=None):
    global s
    worst = {}
    for i in range(ticks):
        t = time.perf_counter()
        c = a.tick(s)
        clock.append(time.perf_counter() - t)
        w.command(c)
        s = w.step()
        if i % 5 == 0:
            for k, v in w.touching().items():
                worst[k] = max(worst.get(k, 0), round(v, 1))
        if until and until():
            break
    return worst


for x in "lr":
    a.pose(x, arms.FOLD[x])
run(900)
w.solid()
a.worktop = scene.TOP
down = {"r": np.array(((1, 0, 0), (0, 0, 1), (0, -1, 0.0))), "l": np.array(((1, 0, 0), (0, 0, -1), (0, 1, 0.0)))}
HIGH = 0.20                                      # above this over the worktop a palm-down hand would be over the shoulder: reach side-on
rows, last = [], None
for i in range(o.n):
    side = "r" if rng.random() < 0.5 else "l"
    b = np.array(o.box)
    u = b[::2] + (b[1::2] - b[::2]) * rng.random(3)
    p = np.array((scene.FRONT + u[0], u[1] * -arms.SIGN[side], scene.TOP + u[2]))
    if last and last != side:                    # the other arm goes home, up and back, before this one works
        back = a.where(last, "pinch", "cmd")[0]
        a.reach(last, (min(back[0], 0.42), -arms.SIGN[last] * 0.30, scene.TOP + 0.33), down[last])
        run(1500, lambda: not a.moving(last))
        a.pose(last, arms.FOLD[last])
        run(1500, lambda: not a.moving(last))
    if last != side:
        a.reach(side, (0.36, -arms.SIGN[side] * 0.30, scene.TOP + 0.33), down[side])
        run(1500, lambda: not a.moving(side))
    last, t0 = side, w.tick
    R = a.side_on(side, p) if u[2] > HIGH else down[side]
    a.reach(side, p, R, speed=0.4)
    hit = run(2000, lambda: not a.moving(side))
    run(600)                                     # 1.2 s to settle, then the error is the worst of 0.2 s
    k = w.m.body(f"robot0_{'left' if side == 'l' else 'right'}_wrist_yaw_link").id
    err = 0.0
    for _ in range(100):
        run(1)
        tip = w.d.xpos[k] + w.d.xmat[k].reshape(3, 3) @ a.tool(side, "pinch")
        err = max(err, float(np.linalg.norm(tip - p)))
    tilt = np.degrees(np.linalg.norm(arms.rot_log(R @ w.d.xmat[k].reshape(3, 3).T)))
    rows.append({"side": side, "grip": "side" if u[2] > HIGH else "top", "p": p.round(3).tolist(), "err_mm": round(err * 1000, 1), "tilt_deg": round(float(tilt), 1), "s": round((w.tick - t0) * 0.002, 2),
                 "touch": hit, "fallen": s["body"]["fallen"], "tip": a.tipping})
    print(i, rows[-1], flush=True)
    if s["body"]["fallen"]:
        break
e = np.array([r["err_mm"] for r in rows])
out = {"points": o.n, "within_1cm": int((e <= 10).sum()), "median_mm": float(np.median(e)), "worst_mm": float(e.max()), "falls": w.falls, "invalid_ticks": w.invalid,
       "tick_ms_mean": round(float(np.mean(clock)) * 1e3, 3), "tick_ms_p99": round(float(np.percentile(clock, 99)) * 1e3, 3), "seed": o.seed, "box": list(o.box)}
print(json.dumps(out))
if o.out:
    json.dump({"summary": out, "rows": rows}, open(o.out, "w"), indent=1)
