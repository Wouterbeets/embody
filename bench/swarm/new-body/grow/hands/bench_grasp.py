"""Bar 2: grasp and lift five shapes placed 2 cm from where the hand is told, senses on or off.

    python bench_grasp.py --kind cube --n 10 --senses touch,wrist [--out f.json]

Each trial: the thing stands 9 to 19 cm behind the front edge, on the working hand's side, turned up to 0.4 rad. The skill is told a place
exactly --err away (all directions), a worktop up to 1 cm too high or low and an angle up to 0.1 rad off, and knows the shape by name.
It stands
where hands.stance() asks from the told place, 0 to 3 cm short of that and up to 2 cm to either side. Kept: the thing's lowest point at least 8 cm over the worktop for 2 s without a break, no fall. The same seed gives the same trial whatever the senses.
"""
import argparse, json, math, shutil, time
import numpy as np
import scene
import arms, hands


def trial(w, kind, seed, senses, err=0.02, seconds=30.0, hook=None, tug=0.0, side="r"):
    r = np.random.default_rng([seed, list(scene.THINGS).index(kind)])
    x, y, yaw = scene.FRONT + r.uniform(0.09, 0.19), -arms.SIGN[side] * r.uniform(0.02, 0.20), r.uniform(-0.4, 0.4)
    ang, dz, dyaw = r.uniform(0, 2 * math.pi), r.uniform(-0.01, 0.01), r.uniform(-0.1, 0.1)
    told = (x + err * math.cos(ang), y + err * math.sin(ang))
    # it stands where the skill asks for, from the place it was told, give or take what walking there leaves
    stand = hands.stance(hands.Thing.of(kind, told, yaw + dyaw), scene.FRONT, side) + (-r.uniform(0.0, 0.03), r.uniform(-0.02, 0.02))
    s = w.reset(x, y, yaw if side == "r" or kind != "mug" else yaw + math.pi, stand)
    names = tuple({"touch": "tactile", "wrist": "wrist"}[n] for n in senses)
    out_dir = f"/dev/shm/senses_{kind}_{seed}_{'_'.join(senses)}_{time.time_ns()}"
    cfg = scene.SenseCfg()
    cfg.wrist.every = 34                     # 15 Hz: enough to look, half the rendering
    rig = scene.SenseRig(w.m, w.d, names, seed, out_dir, cfg) if names else None
    if "wrist" in senses:                    # only the working hand's camera is looked through
        shoot = rig.wrist.shoot
        blank = (np.zeros((120, 212, 3), np.uint8), np.zeros((120, 212), np.uint16))
        rig.wrist.shoot = lambda d, sd: shoot(d, sd) if sd == side and h.wants_eye() else blank
    a = arms.Arms()
    h = hands.Hand(a, side)
    clock, up, best, held_at, tug_at, touch = [], 0, 0.0, None, None, {}
    for i in range(int(seconds / 0.002)):
        if i == 0:
            w.d.xfrc_applied[:] = 0
        if i == 5:
            for sd in "lr":
                a.pose(sd, arms.FOLD[sd], rate=2.2)
        if i == 650:
            w.solid()
            a.worktop = scene.TOP + dz
            h.grasp(hands.Thing.of(kind, told, yaw + dyaw), scene.TOP + dz)
        if rig:
            s["senses"] = rig.step(s["tick"])
        t = time.perf_counter()
        h.tick(s)
        c = a.tick(s)
        clock.append(time.perf_counter() - t)
        w.command(c)
        s = w.step()
        if tug and tug_at is None and up >= 250:
            tug_at = i
        if tug and tug_at is not None:       # a pull downwards on the thing, up and gone again within a second
            w.d.xfrc_applied[w.thing, 2] = -tug * max(math.sin(math.pi * min((i - tug_at) / 500, 1.0)), 0.0)
        if hook:
            hook(w, a, h, i)
        if i % 5 == 0:
            for k, v in w.touching().items():
                touch[k] = max(touch.get(k, 0), round(v))
            c0, R = w.d.xpos[w.thing], w.d.xmat[w.thing].reshape(3, 3)
            low = min(c0[2] + (R @ np.array(p) * 1.0)[2] - np.abs(R[2]) @ (sz if t_ == scene.BOX else (sz[0], sz[0], sz[1])) for t_, sz, p in scene.THINGS[kind][0]) - scene.TOP
            best = max(best, low)
            up = up + 5 if low > 0.08 else 0
            if up >= (1500 if tug else 1000) and held_at is None:
                held_at = i * 0.002
                break
        if s["body"]["fallen"] or h.status == "failed":
            break
    if rig:
        rig.close()
        shutil.rmtree(out_dir, ignore_errors=True)
    tries = sum(e["what"] == "try" for e in h.log)
    return {"kind": kind, "seed": seed, "senses": list(senses), "kept": held_at is not None, "first": held_at is not None and tries == 1, "err": err, "tug": tug, "contact": w.contact, "tries": tries, "held_s": held_at and round(held_at - 1.3, 2),
            "slips": sum(e["what"] == "slip" for e in h.log), "fallen": s["body"]["fallen"], "best_m": round(float(best), 3), "tick_ms": round(1e3 * float(np.mean(clock)), 3),
            "counter_N": touch, "log": h.log}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--kind", default="cube")
    ap.add_argument("--n", type=int, default=10)
    ap.add_argument("--first", type=int, default=0)
    ap.add_argument("--senses", default="touch,wrist")
    ap.add_argument("--err", type=float, default=0.02)
    ap.add_argument("--tug", type=float, default=0.0, help="newtons of a one-second downward pull once the thing has hung for half a second")
    ap.add_argument("--side", default="r")
    ap.add_argument("--contact", default="kitchen", choices=list(scene.CONTACT))
    ap.add_argument("--out")
    ap.add_argument("-v", action="store_true")
    o = ap.parse_args()
    senses = tuple(x for x in o.senses.split(",") if x)
    w, rows = scene.Counter(o.kind, o.contact), []
    for k in range(o.first, o.first + o.n):
        rows.append(trial(w, o.kind, k, senses, o.err, tug=o.tug, side=o.side))
        r = rows[-1]
        print(o.kind, k, "+".join(senses) or "none", "KEPT" if r["kept"] else "lost", "tries", r["tries"], "s", r["held_s"], "slips", r["slips"], "fell" if r["fallen"] else "", "best", r["best_m"], r["counter_N"], flush=True)
        if o.v or not r["kept"]:
            for e in r["log"]:
                print("    ", e)
    if o.out:
        json.dump(rows, open(o.out, "w"))
