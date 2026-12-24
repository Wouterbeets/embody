"""Counter to sink in real RoboCasa rooms, in-process.  $SIM/venv/bin/python bench_rooms.py --body DIR --layouts 1-5,7-11 [--seconds 90]

World, floor fix, clip guard and the 500-tick hold are the kit's runner (kit/kitchen/visit_senses.py); only the jail, the pictures and the detector
are left out. The eye is a stand-in: true places in view of the head camera, with the noise of the plain kitchen's stand-in. Rooms 6, 12, 18 ... are refused.
"""
import argparse, json, math, os, re, sys, tempfile, time, traceback
from collections import deque
from multiprocessing import get_context
from pathlib import Path

CLASSES = ("drawer", "door", "appliance", "mw_handle", "mw_start", "mw_stop", "coffee", "faucet", "spout", "sink", "object")


def load_world(kit, layout, style, seed, cap_s, out, pictures=False):
    """The runner's world, without rendering unless `pictures`. Changes the working directory."""
    for d in ("private", "view/retina", "view/senses"):
        (out / d).mkdir(parents=True, exist_ok=True)
    os.chdir(out)
    E = Path(kit) / "embody"
    H = E / "bench/kitchen60/harness/fresh60"
    sys.path[:0] = [str(kit), str(E / "bench/robocasa"), str(H), str(H / "kit")]
    import builtins, importlib.util
    import numpy as np, yaml
    yaml.safe_load = lambda f: yaml.load(f, Loader=yaml.CSafeLoader)
    import world

    class Clock:
        ticks = 0
        def monotonic(self): return self.ticks * 0.002
        def __getattr__(self, k): return getattr(time, k)
    clock = world.time = Clock()
    builtins.IS_FLOOR = lambda n: bool(re.fullmatch(r"floor_(\d+_)?room_main", n))
    for name, folder in (("floor", H / "kit"), ("spawn", H / "kit"), ("observe_world", H)):
        src, k = re.subn(r'(\b\w+) == "floor_room_main"', r"IS_FLOOR(\1)", (folder / f"{name}.py").read_text())
        assert k == 1, (name, k)
        mod = importlib.util.module_from_spec(importlib.util.spec_from_file_location(name, folder / f"{name}.py"))
        sys.modules[name] = mod
        exec(compile(src, str(folder / f"{name}.py"), "exec"), mod.__dict__)
    import observe_world as ow
    ow.time = clock

    class NoRenderer:
        def __init__(self, *a, **k): pass
        def close(self): pass

    def head_only(self):                                                      # as the runner does it
        self._renderer.update_scene(self.env.sim.data._data, camera=self.head_cam, scene_option=self._vopt)
        f = np.zeros((self.panel_h, self.panel_w * self.n_panels, 3), np.uint8)
        f[:, :self.panel_w] = self._renderer.render()
        self.retina.publish(f)
    if pictures:
        world.RoboCasaG1World._render_retina = head_only
    else:
        world.mujoco = type("M", (), {"__getattr__": lambda s, k: NoRenderer if k == "Renderer" else getattr(sys.modules["mujoco"], k)})()
        make = world.robosuite.make
        world.robosuite.make = lambda *a, **k: make(*a, **{**k, "has_offscreen_renderer": False})
        world.RoboCasaG1World._render_retina = lambda self: setattr(self.retina, "seq", self.retina.seq + 1)      # the number of a frame, not its picture
    w = world.RoboCasaG1World(tasks=["PickPlaceCounterToSink"], seed=seed, layout_id=layout, style_id=style, duration_s=cap_s, retina_path="view/retina/retina.bin",
                              retina_state_path=str(out / "view/retina/retina.bin"), spec_path="view/spec.json", render_every=50, rt_scale=0.0)
    return w, ow, clock


class RoomNet:
    """get(after) as vision.Net answers. Same noise as StandInNet of the plain kitchen: 1.5 px, 10% depth, 15% of sightings lost, hidden things unseen."""

    def __init__(self, w, seed):
        import mujoco, numpy as np
        self.mj, self.np, self.w, self.rng, self.out, self.last = mujoco, np, w, np.random.default_rng([seed, 7]), deque(maxlen=4), None
        env = w.env
        self.m, self.d = env.sim.model._model, env.sim.data._data
        self.cam = self.m.camera(w.head_cam).id
        self.f = 120.0 / math.tan(math.radians(self.m.cam_fovy[self.cam]) / 2)
        self.objects = {n: env.obj_body_id[n] for n in env.objects}
        basins = [np.array(s) for s in env.sink.get_int_sites(relative=False).values()]                 # each: p0, px, py, pz
        self.basins, points = len(basins), np.concatenate(basins)
        self.sink = np.mean([0.5 * (s[1] + s[2]) for s in basins], 0)                                    # a double sink gets one mark, on its middle
        self.sink[2] = points[:, 2].max()
        self.front = np.array([math.sin(env.sink.rot), -math.cos(env.sink.rot), 0.0])
        self.half = tuple(0.5 * np.ptp(points[:, :2], axis=0))

    def shoot(self, tick, seq):
        np, m, d, r = self.np, self.m, self.d, self.rng
        R, C = d.cam_xmat[self.cam].reshape(3, 3), d.cam_xpos[self.cam].copy()
        dets = []
        for cls, p, body in [("sink", self.sink, None)] + [("object", d.xpos[b], b) for b in self.objects.values()]:
            q = R.T @ (np.asarray(p) - C)
            if q[2] > -0.15 or -q[2] > 2.6:
                continue
            u, v = 160 - self.f * q[0] / q[2], 120 + self.f * q[1] / q[2]
            if not (4 <= u < 316 and 4 <= v < 236) or r.random() < 0.15:
                continue
            ray, g = R @ q, np.full(1, -1, np.int32)
            n = np.linalg.norm(ray)
            hit = self.mj.mj_ray(m, d, C, ray / n, np.array([0, 1, 0, 0, 0, 0], np.uint8), 1, int(m.cam_bodyid[self.cam]), g)
            if 0 <= hit < n - 0.06 and (body is None or m.body_rootid[m.geom_bodyid[g[0]]] != m.body_rootid[body]):
                continue
            depth = -q[2] * (0.90 if cls == "object" else 0.97) * math.exp(0.10 * r.standard_normal())
            nc = R.T @ (self.front + 0.15 * r.standard_normal(3) if body is None else np.array([0.0, 0.0, 1.0]))      # as the real eye: a sink faces its user, an object up
            dets.append((CLASSES.index(cls), float(np.clip(0.75 + 0.12 * r.standard_normal(), 0.35, 1)), float(u + 1.5 * r.standard_normal()), float(v + 1.5 * r.standard_normal()), float(depth), tuple(nc.tolist()), False))
        self.out.append((seq, tick, dets))

    def step(self, state):
        seq = state["retina"]["seq"]
        if seq != self.last:
            self.last = seq
            self.shoot(state["tick"], seq)
        self.tick = state["tick"]

    def get(self, after):
        return next(((q, dets, b"") for q, t, dets in self.out if q > after and self.tick >= t + 20), None)


def run(job):
    a, layout = job
    out = Path(tempfile.mkdtemp(prefix=f"room{layout}_", dir="/dev/shm"))
    log = open(out / "stdout.txt", "w")
    keep = os.dup(1), os.dup(2)
    os.dup2(log.fileno(), 1); os.dup2(log.fileno(), 2)
    try:
        r = visit(a, layout, out)
    except Exception:
        r = {"layout": layout, "held": False, "crash": traceback.format_exc(limit=-6)[-900:]}
    sys.stdout.flush(); sys.stderr.flush()
    os.dup2(keep[0], 1); os.dup2(keep[1], 2)
    return r


def visit(a, layout, out):
    t0 = time.time()
    w, ow, clock = load_world(a["kit"], layout, a["style"] or layout, a["seed"], a["seconds"], out, a["eye"] == "real")
    load_s = time.time() - t0
    import numpy as np
    from g1_senses import SenseRig
    os.environ["SELF_HOME"], os.environ["G1_SPEC"] = str(out / "state"), str(out / "view/spec.json")
    os.makedirs(out / "state")
    os.environ["EYE"] = "in-step" if a["eye"] == "real" else "stand-in"
    sys.path.insert(0, a["body"])
    import servo
    for item in filter(None, a["set"].split(",")):
        where, value = item.split("="); mod, name = where.split(".")
        setattr(__import__(mod), name, float(value))
    m, d = w.env.sim.model._model, w.env.sim.data._data
    rig = SenseRig(m, d, senses=tuple(a["senses"].split(",")), seed=a["seed"], out_dir=str(out / "view/senses"), ray_groups=[0, 1, 1, 0, 0, 0], scene_option=w._vopt) if a["senses"] else None
    net, sv = RoomNet(w, a["seed"] + layout), servo.Servo(str(out / "state"))
    if a["eye"] != "real":                                                    # the real one reads every picture at once: no delay, unlike on a robot
        sv.body.ctx.modules["eye"].net = net
    obj = net.objects["obj"]
    ax = -net.front[:2]
    rel = lambda p: [round(float(ax[1] * (p[0] - net.sink[0]) - ax[0] * (p[1] - net.sink[1])), 2), round(float(ax @ (np.asarray(p[:2]) - net.sink[:2])), 2), round(float(p[2] - net.sink[2]), 2)]
    scene = {"obj": rel(d.xpos[obj]), "robot": rel(d.qpos[w.mmap["base_qpos_adr"]:][:3]), "yaw": round(math.degrees(math.atan2(ax[1], ax[0]))), "lies": round(math.degrees(math.atan2(w._spawn_fwd[1], w._spawn_fwd[0]))), "rim": round(float(net.sink[2]), 3),
             "basins": net.basins, "half": [round(float(h), 2) for h in net.half], "size": [round(float(x), 2) for x in w.env.objects["obj"].size], "moved": getattr(w, "spawn_moved", None)}
    cost, events, trace, first_up, falls_after, held = [], [], [], None, 0, None
    watch = a.get("watch")
    for k in range(int(a["seconds"] * 500)):
        f0 = w.fall_count
        s = w.step(); clock.ticks += 1
        if ow.holds or w._success_hold_ticks >= 500:
            held = s["tick"]
            break
        up = s["body"]["pelvis_pos"][2] > 0.66 and s["body"]["upright"] > 0.92
        first_up = first_up or (s["tick"] if up else None)
        if w.fall_count > f0:
            falls_after += 1
            events.append((round(s["tick"] * .002, 1), "FALL", sv.step["bet"] and sv.step["bet"]["id"]))
        if rig: s["senses"] = rig.step(s["tick"])
        if a["eye"] != "real": net.step(s)
        t = time.perf_counter(); act = sv.tick(s); cost.append(time.perf_counter() - t)
        if act: w.apply_command({k: list(map(float, v)) for k, v in act.items()})
        for r in sv.step["result"]: events.append((round(s["tick"] * .002, 1), r["id"], r["outcome"], r.get("why", "")))
        if watch and k % int(500 * watch) == 0:
            T, N = sv.body.ctx.modules["tasks"], sv.body.ctx.modules["nav"]
            trace.append([round(k * .002, 1), T.phase, sv.step["bet"] and sv.step["bet"]["id"], "me", rel(s["body"]["pelvis_pos"]), "z", s["body"]["pelvis_pos"][2], "yaw", round(math.degrees(sv.body.ctx.s.yaw)), "obj", rel(d.xpos[obj]),
                          "seen", {c: [rel(p) + [round(dd, 3), round(v, 1)] for p, dd, v, _ in sv.body.ctx.modules["eye"].find(c)[:4]] for c in ("object", "sink")},
                          "top", round(T.counter.top - float(net.sink[2]), 3), "front", T.counter.front and round(T.counter.front - (math.cos(T.axis) * net.sink[0] + math.sin(T.axis) * net.sink[1]), 2), "plan", T.plan and {k: v if isinstance(v, int) else np.round(v, 2).tolist() for k, v in T.plan.items()}, N.state, N.goal and rel((N.goal.x, N.goal.y, 0))[:2],
                          "hand", T.hand is not None and T.hand.at is not None and [round(float(v), 2) for v in T.hand.at], "force", np.round(getattr(N.arms, "force", [0]), 0).tolist(), "clear", s["spatial"]["clearance_8"]])
    sv.close()
    errors = [l for l in open(out / "state/events.jsonl") if "rung_error" in l]
    return {"layout": layout, "lang": w.lang, "held": held is not None, "held_s": held and round(held * .002, 1), "first_up_s": first_up and round(first_up * .002, 1), "falls": falls_after, "invalid": w.invalid_ticks, "events": events[:60],
            "scene": scene, "end": rel(d.xpos[obj]), "tick_ms_mean": round(1e3 * float(np.mean(cost)), 2), "errors": len(errors), "error": errors[0][-500:] if errors else None, "load_s": round(load_s, 1), "wall_s": round(time.time() - t0, 1), "trace": trace}


def numbers(text):
    for part in text.split(","):
        lo, _, hi = part.partition("-")
        yield from range(int(lo), int(hi or lo) + 1)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--body", required=True); p.add_argument("--layouts", default="1-5"); p.add_argument("--style", type=int); p.add_argument("--seed", type=int, default=777)
    p.add_argument("--eye", choices=("stand-in", "real"), default="stand-in"); p.add_argument("--seconds", type=float, default=90); p.add_argument("--senses", default="lidar"); p.add_argument("--set", default=""); p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--kit", default=str(Path(__file__).resolve().parent / "kitchen")); p.add_argument("--out"); p.add_argument("--watch", type=float, default=0)
    a = vars(p.parse_args())
    a["body"], a["kit"] = os.path.abspath(a["body"]), os.path.abspath(a["kit"])
    rooms = [n for n in numbers(a["layouts"]) if n % 6]                       # every sixth room is kept for the final comparison
    res = []
    with get_context("spawn").Pool(a["jobs"], maxtasksperchild=1) as pool:
        for r in pool.imap_unordered(run, [(a, n) for n in rooms], chunksize=1):
            res.append(r); print(json.dumps(r), flush=True)
    good = [r for r in res if r["held"]]
    summary = {"held": f"{len(good)}/{len(res)}", "median_s": sorted(r["held_s"] for r in good)[len(good) // 2] if good else None, "falls": sum(r.get("falls", 0) for r in res), "eye": a["eye"], "seed": a["seed"], "senses": a["senses"]}
    print("SUMMARY", json.dumps(summary))
    if a["out"]: json.dump({"summary": summary, "trials": res}, open(a["out"], "w"), indent=1)
