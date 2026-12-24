"""Counter to sink in the plain kitchen.  python bench_tasks.py --body DIR --seeds 0-9 [--puppet] [--stand] [--restart 3.0,9.0] [--senses lidar]

--puppet   whichever of getup.py and walk.py the body lacks is faked: an outside force lifts the pelvis up and carries it at the commanded velocity, and furniture can still
           stop it. For growing navigation and hands before getup and walk exist. Never a result.
--restart  throw the body away at these times and start a new one from its SELF_HOME, as a hot install does.
--near     start standing beside the target: hands only.
Judged from the floor unless --stand. Truth is read only to judge, never handed to the body.
"""
import argparse, json, math, os, sys, tempfile, time
os.environ.setdefault("EYE", "stand-in")
from multiprocessing import get_context
from pathlib import Path
import numpy as np


class Puppet:
    """Stands in for getup and walk at once. Cheats by pushing the pelvis from outside."""
    cycle = 60

    def __init__(self, world, spec):
        self.w, self.spec, self.v, self.at, self.on = world, spec, (0, 0, 0), None, False

    def reset(self):
        self.at = None

    def done(self, state):
        return state["body"]["pelvis_pos"][2] > .7

    def tick(self, state, vel=(0, 0, 0)):
        import robot_core as core
        self.v, self.on = vel, True
        q = np.array(core.STAND, float)
        kp = self.spec.kp.copy(); kp[:15] = 150
        return core.command(q, kp, self.spec.kd * 1.5)

    def force(self):
        w, d = self.w, self.w.d
        f = d.xfrc_applied[w.pelvis]
        f[:] = 0
        if not self.on:
            self.at = None; return
        self.on = False
        p, q = d.qpos[w.bq:w.bq + 3], d.qpos[w.bq + 3:w.bq + 7]
        R = d.xmat[w.pelvis].reshape(3, 3)
        if self.at is None:
            yaw = math.atan2(R[1, 0], R[0, 0]) if abs(R[2, 0]) < .8 else math.atan2(-R[1, 2], -R[0, 2])
            self.at = [p[0], p[1], p[2], yaw]
        a = self.at
        c, s = math.cos(a[3]), math.sin(a[3])
        a[0] += (c * self.v[0] - s * self.v[1]) * .002; a[1] += (s * self.v[0] + c * self.v[1]) * .002; a[3] += self.v[2] * .002
        for k in (0, 1): a[k] = min(p[k] + .04, max(p[k] - .04, a[k]))
        a[2] = min(.735, a[2] + .0008)
        v = d.qvel[w.bv:w.bv + 6]
        f[:3] = np.clip(6000 * (np.array(a[:3]) - p) - 700 * v[:3], -450, 450) + (0, 0, 200)
        c, s = math.cos(a[3]), math.sin(a[3])
        E = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.]]) @ R.T
        ang = math.acos(max(-1, min(1, (np.trace(E) - 1) / 2)))
        ax = np.array([E[2, 1] - E[1, 2], E[0, 2] - E[2, 0], E[1, 0] - E[0, 1]])
        n = np.linalg.norm(ax)
        f[3:] = np.clip(600 * ax / max(n, 1e-9) * min(ang, .5) - 60 * (R @ v[3:]), -250, 250)


def beside(build, back=.24, shift=.04):
    """Start standing at the place the first sweep wants, to test hands without legs."""
    def wrapped(seed, target=None):
        m, sc = build(seed, target)
        x = m.body("thing_0").pos[0]
        sc["spawn"] = (sc["sink"][0] + .5 * (x - sc["sink"][0]) + math.copysign(.13 - shift, x - sc["sink"][0]), sc["front"] - back)
        return m, sc
    return wrapped


def run(job):
    a, seed = job
    os.environ["SELF_HOME"] = home = tempfile.mkdtemp()
    sys.path[:0] = [a["body"], a["sensors"]]
    from plain_kitchen import PlainKitchen, StandInNet
    if a["near"]:
        import plain_kitchen
        plain_kitchen.build = beside(plain_kitchen.build, *(float(dict(i.split("=") for i in a["set"].split(",") if i).get(k, v)) for k, v in (("tasks.BACK", .24), ("tasks.SHIFT", .04))))
        a = {**a, "stand": True}
    senses = tuple(x for x in a["senses"].split(",") if x)
    w = PlainKitchen(seed, senses, supine=not a["stand"], out_dir=tempfile.mkdtemp(dir="/dev/shm") if senses else None)
    import robot_core
    spec = os.path.join(home, "spec.json"); w.spec(spec); robot_core.SPEC_PATHS = (spec,)
    import motor, servo, parts
    for item in filter(None, a["set"].split(",")):              # try a number without editing the body
        where, value = item.split("="); mod, name = where.split(".")
        setattr(__import__(mod), name, float(value))
    net = None
    puppet = Puppet(w, robot_core.Spec()) if a["puppet"] else None

    def born():
        nonlocal net
        if puppet:
            build = parts.build
            def with_puppet(ctx):
                ctx.parts.update({n: puppet for n in ("getup", "walk") if not os.path.exists(os.path.join(a["body"], n + ".py"))})
                return build(ctx)
            parts.build = with_puppet
            b = motor.Body(); parts.build = build
        else:
            b = motor.Body()
        net = net or StandInNet(w, seed)
        w.on_frame = [net.shoot]
        b.ctx.modules["eye"].net = net
        return servo.Servo(home, b)
    sv, act, cost, t0, log = born(), None, [], time.time(), []
    cuts = [int(float(x) * 500) for x in a["restart"].split(",") if x]
    film = []
    for k in range(int(a["seconds"] * 500)):
        state = w.step(act)
        if k in cuts:
            sv = born()                       # no goodbye: the old one is simply gone
        t = time.perf_counter(); act = sv.tick(state); cost.append(time.perf_counter() - t)
        if puppet: puppet.force()
        for r in sv.step["result"]: log.append((w.tick, r["id"], r["outcome"], r.get("why", ""), r["ticks"]))
        if a["film"] and k % a["film"] == 0: film.append((w.d.qpos.copy(), sv.step["bet"] and sv.step["bet"]["id"]))
        if w.held_at or a["first"] and any(l[1].startswith("tasks.sweep") and l[2] == "missed" for l in log): break
    sv.close()
    errors = [json.loads(l)["payload"] for l in open(os.path.join(home, "events.jsonl")) if "rung_error" in l]
    miss = [l for l in log if l[2] == "missed"]
    if a["film"]: np.save(f"/tmp/film_{seed}.npy", np.array([f[0] for f in film])); json.dump([f[1] for f in film], open(f"/tmp/film_{seed}.json", "w"))
    p, s = w.d.xpos[w.things[0]], w.scene
    r = {"seed": seed, "target": s["target"], "held": w.held_at is not None, "held_s": w.held_at and round(w.held_at * .002, 1), "first_true_s": w.first_true and round(w.first_true * .002, 1),
         "falls": w.falls, "tries": sum(l[1].startswith("tasks.") and l[2] != "cancelled" for l in log), "misses": [f"{l[1]}@{l[0] * .002:.1f}: {l[3]}" for l in miss][:8],
         "object": [round(float(p[0] - s["sink"][0]), 2), round(float(p[1] - s["front"]), 2), round(float(p[2]), 2)],
         "tick_ms_mean": round(1e3 * float(np.mean(cost)), 3), "tick_ms_p99": round(1e3 * float(np.quantile(cost, .99)), 3), "errors": len(errors), "error": errors[0]["error"][-400:] if errors else None, "wall_s": round(time.time() - t0, 1)}
    if a["log"]: r["log"] = log
    w.close()
    return r


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--body", required=True); p.add_argument("--seeds", default="0-9"); p.add_argument("--senses", default="lidar")
    p.add_argument("--sensors", default=str(Path(__file__).resolve().parent / "sensors")); p.add_argument("--seconds", type=float, default=90)
    p.add_argument("--puppet", action="store_true"); p.add_argument("--stand", action="store_true"); p.add_argument("--first", action="store_true", help="stop when the first attempt has missed")
    p.add_argument("--set", default="", help="module.NAME=number,..."); p.add_argument("--near", action="store_true"); p.add_argument("--restart", default="")
    p.add_argument("--jobs", type=int, default=4); p.add_argument("--out"); p.add_argument("--log", action="store_true"); p.add_argument("--film", type=int, default=0)
    a = p.parse_args()
    a.body, a.sensors = os.path.abspath(a.body), os.path.abspath(a.sensors)
    seeds = []
    for part in a.seeds.split(","):
        lo, _, hi = part.partition("-"); seeds += range(int(lo), int(hi or lo) + 1)
    out = []
    with get_context("spawn").Pool(a.jobs, maxtasksperchild=1) as pool:
        for r in pool.imap(run, [(vars(a), s) for s in seeds]):
            print(json.dumps(r), flush=True); out.append(r)
    held = [r["held_s"] for r in out if r["held"]]
    s = {"held": f"{len(held)}/{len(out)}", "median_s": float(np.median(held)) if held else None, "falls": sum(r["falls"] for r in out), "errors": sum(r["errors"] for r in out), "options": {k: v for k, v in vars(a).items() if k in ("senses", "puppet", "stand", "near", "restart", "seconds", "first", "set")}}
    print("SUMMARY", json.dumps(s))
    if a.out: json.dump({"summary": s, "trials": out}, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
