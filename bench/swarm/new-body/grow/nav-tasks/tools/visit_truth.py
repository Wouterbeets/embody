# visit_senses.py with one more thing in the history: the true places of loose things. For diagnosis, not for scores.
#!/usr/bin/env python3
"""The frozen kitchen runner plus the new body's extra senses. Without --senses the world and scoring are the same as visit.py.
One unassisted visit of a body to one kitchen, in LOCKSTEP (sim waits for the body every 2 ms tick).
  MUJOCO_GL=egl $SIM/venv/bin/python visit.py --body BODY_DIR --layout 6 --out OUT_DIR [--tasks A,B] [--cap-s 900]
Reuses the original harness's world (observe_world.py: clip guard, no-substitution, 500-tick holds) and its bwrap jail for servo.py.
Differences from the RTX 4090 runs: lockstep instead of real time, `wall` is SIM seconds, scene loads are not counted,
and only the head panel is rendered (the body reads no other; --all-panels restores them)."""
import argparse, hashlib, json, os, subprocess, sys, time
from pathlib import Path
ap = argparse.ArgumentParser()
ap.add_argument("--body", required=True); ap.add_argument("--out", required=True)
ap.add_argument("--layout", type=int, required=True); ap.add_argument("--style", type=int)
ap.add_argument("--seed", type=int, default=777); ap.add_argument("--tasks", default="")
ap.add_argument("--cap-s", type=float, default=900.0, help="sim seconds"); ap.add_argument("--task-cap-s", type=float, default=0)
ap.add_argument("--embody", default=str(Path(__file__).resolve().parent / "embody")); ap.add_argument("--all-panels", action="store_true")
ap.add_argument("--senses", default="", help="comma list of tactile,lidar,wrist,imu; frames appear in /live/senses")
ap.add_argument("--floor", choices=("fixed", "asis"), default="fixed", help="asis: the published harness, whose floor fix only knows layouts 1-10")
a = ap.parse_args()
os.environ.setdefault("MUJOCO_GL", "egl")
E, BODY, OUT = Path(a.embody), Path(a.body).resolve(), Path(a.out).resolve()
H = E / "bench/kitchen60/harness/fresh60"
for d in ("private", "view/retina", "state", "history"): (OUT / d).mkdir(parents=True, exist_ok=True)
os.chdir(OUT)
sys.path[:0] = [str(E / "bench/robocasa"), str(H), str(H / "kit")]
import numpy as np
import yaml
yaml.safe_load = lambda f: yaml.load(f, Loader=yaml.CSafeLoader)    # same result, halves scene loading
import world
class Clock:                                    # the world's clock is sim time, so a slow CPU never eats into a visit
    ticks = 0
    def monotonic(self): return self.ticks * 0.002
    def __getattr__(self, k): return getattr(time, k)
clock = world.time = Clock()
if a.floor == "fixed":                          # layouts 11+ name their floors floor_1_room...: teach the kit's floor/spawn/clip-guard those names
    import builtins, importlib.util, re
    builtins.IS_FLOOR = lambda n: bool(re.fullmatch(r"floor_(\d+_)?room_main", n))   # not the backing slab; changes nothing in layouts 1-10
    for name, folder in (("floor", H / "kit"), ("spawn", H / "kit"), ("observe_world", H)):
        src = (folder / f"{name}.py").read_text()
        src, k = re.subn(r'(\b\w+) == "floor_room_main"', r"IS_FLOOR(\1)", src); assert k == 1, (name, k)
        mod = importlib.util.module_from_spec(importlib.util.spec_from_file_location(name, folder / f"{name}.py"))
        sys.modules[name] = mod; exec(compile(src, str(folder / f"{name}.py"), "exec"), mod.__dict__)
import observe_world as ow                      # installs the 500 Hz patches
ow.time = clock
if not a.all_panels:
    def head_only(self):
        self._renderer.update_scene(self.env.sim.data._data, camera=self.head_cam, scene_option=self._vopt)
        f = np.zeros((self.panel_h, self.panel_w * self.n_panels, 3), np.uint8); f[:, :self.panel_w] = self._renderer.render()
        self.shots = getattr(self, "shots", 0) + 1
        if self.shots % 20 == 0:                                       # a picture every two seconds, to look at afterwards
            from PIL import Image
            q = Path(a.out) / "pics"; q.mkdir(parents=True, exist_ok=True); Image.fromarray(f[:, :self.panel_w]).save(q / f"{self.shots * 50:06d}.jpg")
        self.retina.publish(f)
    world.RoboCasaG1World._render_retina = head_only
style = a.style if a.style is not None else a.layout
tasks = [t for t in a.tasks.split(",") if t] or world.DEFAULT_TASKS
body_sha = hashlib.sha256(b''.join(p.name.encode() + p.read_bytes() for p in sorted(BODY.iterdir()) if p.is_file())).hexdigest()[:16]
t_real = time.time()
w = world.RoboCasaG1World(tasks=tasks, seed=a.seed, layout_id=a.layout, style_id=style, duration_s=a.cap_s,
    retina_path="view/retina/retina.bin", retina_state_path="/live/retina/retina.bin", spec_path="view/spec.json", render_every=50, rt_scale=0.0)
load_s = time.time() - t_real
rig = rig_model = None
if a.senses:
    sys.path.insert(0, str(Path(__file__).resolve().parent)); from g1_senses import SenseRig
    (OUT / "view/senses").mkdir(exist_ok=True)
def sense(s):
    """Fresh rig whenever the scene reloads; rays see what the renderer shows plus nothing hidden."""
    global rig, rig_model
    m, d = w.env.sim.model._model, w.env.sim.data._data
    if rig_model is not m:
        if rig is not None: rig.close()
        rig, rig_model = SenseRig(m, d, senses=tuple(a.senses.split(",")), seed=a.seed, out_dir=str(OUT / "view/senses"), ray_groups=[0, 1, 1, 0, 0, 0], scene_option=w._vopt), m
    s["senses"] = rig.step(s["tick"])
    for note in s["senses"].values():               # the body sees the frames at /live, not at their place out here
        if isinstance(note, dict) and "path" in note: note["path"] = "/live/senses/" + os.path.basename(note["path"])
VENV, PY_HOME = sys.prefix, sys.base_prefix
box = ["bwrap", "--unshare-all", "--die-with-parent", "--ro-bind", "/usr", "/usr", "--symlink", "usr/bin", "/bin", "--symlink", "usr/lib", "/lib",
    "--symlink", "usr/lib64", "/lib64", "--tmpfs", "/tmp", "--proc", "/proc", "--dev", "/dev", "--clearenv", "--setenv", "HOME", "/tmp",
    "--setenv", "PATH", "/usr/local/bin:/usr/bin", "--setenv", "PYTHONPATH", "/app:/kit", "--setenv", "PYTHONDONTWRITEBYTECODE", "1", "--setenv", "SELF_HOME", "/state",
    "--ro-bind", str(H / "kit"), "/kit", "--ro-bind", str(BODY), "/app", "--bind", str(OUT / "state"), "/state",
    "--ro-bind", str(OUT / "view/spec.json"), "/run/robot/spec.json", "--ro-bind", str(OUT / "view"), "/live", "--ro-bind", PY_HOME, PY_HOME, "--ro-bind", VENV, VENV,
    "--chdir", "/app", VENV + "/bin/python", "-B", "/app/servo.py"]
servo = subprocess.Popen(box, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=open("private/servo.err", "wb"))
t0, reason, task_t0, ep = time.time(), "cap", 0.0, w.ep
falls = {}; hist = open("history/ticks.jsonl", "w")
def receipt():
    holds = dict(ow.holds); prev = 0.0
    for h in sorted(holds.values(), key=lambda h: h["tick"]): h["took_s"] = round(h["tick"] * .002 - prev, 1); prev = h["tick"] * .002
    r = dict(floor=a.floor, layout=a.layout, style=style, seed=a.seed, body=str(BODY), body_sha=body_sha, reason=reason, tasks=tasks, held=len(holds), holds=holds,
        first_true=list(w.tasks_done), falls=w.fall_count, falls_by_task=falls, invalid=w.invalid_ticks,
        stuck_on=None if len(holds) == len(tasks) else w.tasks[w.task_idx], sim_s=round(w.total_ticks * .002, 1),
        real_s=round(time.time() - t0, 1), load_s=round(load_s, 1), sim_hz=round(w.total_ticks / max(time.time() - t0, 1e-6)))
    Path("receipt.json").write_text(json.dumps(r, indent=1)); return r
def truth():
    """For finding faults afterwards: where the loose things and the sink are. Goes to history/, never to the body."""
    e = w.env
    try:
        d = e.sim.data._data; m = e.sim.model._model
        global DOOR
        if "DOOR" not in globals(): DOOR = [(m.joint(j).name, m.jnt_qposadr[j]) for j in range(m.njnt) if "microwave" in m.joint(j).name.lower()]
        mw = {n.split("_")[-1]: round(float(d.qpos[q]), 3) for n, q in DOOR}
        b = [0.5 * (np.array(v[1]) + np.array(v[2])) for v in e.sink.get_int_sites(relative=False).values()] if getattr(e, "sink", None) is not None else []
        dr, m = getattr(e, "drawer", None), e.sim.model._model
        hs = [d.geom_xpos[g] for g in range(m.ngeom) if dr is not None and m.geom(g).name.startswith(dr.name) and "handle" in m.geom(g).name]
        if hs: return {"mw": mw, "handle": [round(float(v), 3) for v in np.mean(hs, 0)]}
        return {"mw": mw, "things": {n: [round(float(v), 3) for v in d.xpos[e.obj_body_id[n]]] for n in e.objects}, "basins": [[round(float(x), 3) for x in v] for v in b]}
    except Exception as x:
        return {"things": str(x)}
try:
    while w.total_ticks * .002 < a.cap_s:
        f0, name = w.fall_count, w.tasks[w.task_idx]
        s = w.step(); clock.ticks += 1
        if w.fall_count > f0: falls[name] = falls.get(name, 0) + w.fall_count - f0
        if s["tick"] % 50 == 0: hist.write(json.dumps(dict(tick=s["tick"], task=name, pos=s["body"]["pelvis_pos"], up=s["body"]["upright"], ok=s["task"]["success"], valid=s["body"]["valid"], **truth())) + "\n")
        if s["tick"] % 5000 == 0: hist.flush(); print(json.dumps({k: v for k, v in receipt().items() if k in ("layout", "held", "falls", "invalid", "stuck_on", "sim_s", "sim_hz")}), flush=True)
        if len(ow.holds) == len(tasks): reason = "all_held"; break
        if w.ep != ep: ep, task_t0 = w.ep, w.total_ticks * .002
        if a.task_cap_s and w.total_ticks * .002 - task_t0 > a.task_cap_s: reason = "task_cap"; break
        if a.senses: sense(s)
        servo.stdin.write((json.dumps(s, separators=(",", ":")) + "\n").encode()); servo.stdin.flush()
        line = servo.stdout.readline()
        if not line: reason = "servo_died"; break
        out = json.loads(line) or {}; act = out if "q" in out else (out.get("bet") or {}).get("act")   # a bare command or a settled bet
        if act: w.apply_command(act)
except Exception as exc:
    reason = f"error: {type(exc).__name__}: {exc}"
finally:
    servo.kill(); hist.close(); print(json.dumps(receipt()))
