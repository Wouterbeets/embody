#!/usr/bin/env python3
"""One outing of the one robot: a house that stays as it leaves it, a story, and a referee. Lockstep: the world waits for the body every 2 ms.

  MUJOCO_GL=egl python outing.py --layout 54 --out OUT [--story story.json] [--lessons go,withdraw,back,remember,map,later] [--cap-s 900]

What the world gives the body: its own joints, pose and touch as in the kitchen champion's runs, the head camera, where the ball is, and for each
job whether it is done right now (RoboCasa's own rule). The plan carries a floor plan: where RoboCasa would stand it for each job.
What the world does for it: hands it the ball. Nothing else is moved, reset or reloaded.
"""
import argparse
import builtins
import hashlib
import importlib.util
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--layout", type=int, required=True); ap.add_argument("--style", type=int); ap.add_argument("--seed", type=int, default=777)
ap.add_argument("--out", required=True); ap.add_argument("--story"); ap.add_argument("--lessons", default="go,withdraw,back,remember,map,later")
ap.add_argument("--cap-s", type=float, default=900., help="simulated seconds")
ap.add_argument("--mind", action="store_true", help="a mind plans: letters go to OUT/mind/letter-N.md, its answer is awaited in OUT/mind/plan-N.json (the world stands still meanwhile)")
ap.add_argument("--kitchen-body", type=Path, help="the body that knows the kitchen skills; default: the kitchen champion")
ap.add_argument("--say", help="with --mind: what the robot is told, in plain words")
a = ap.parse_args()
os.environ.setdefault("MUJOCO_GL", "egl")
HERE = Path(__file__).resolve().parent
E, OUT = HERE.parents[2], Path(a.out).resolve()
H, CHAMPION = E / "bench/kitchen60/harness/fresh60", E / "bench/kitchen60/runs/2-unknown-k54/body"
KITCHEN = (a.kitchen_body or CHAMPION).resolve()
STORY = json.loads(Path(a.story).read_text()) if a.story else json.loads((HERE / "stories/hoops_then_dinner.json").read_text())
shutil.rmtree(OUT / "state", ignore_errors=True)
for d in ("private", "view/retina", "state/inbox"):
    (OUT / d).mkdir(parents=True, exist_ok=True)

# --- the body: the kitchen body's files, ours on top
APP = OUT / "body"
shutil.rmtree(APP, ignore_errors=True); shutil.copytree(KITCHEN, APP, ignore=shutil.ignore_patterns("__pycache__"))
for so in CHAMPION.glob("*.so"):            # compiled from the .c files beside them; a body with the same source may come without
    c = so.name.removeprefix("lib").replace(".so", ".c")
    if not (APP / so.name).exists() and (APP / c).read_bytes() == (CHAMPION / c).read_bytes(): shutil.copy(so, APP)
(APP / "motor.py").rename(APP / "kitchen_motor.py")
for f in [*(HERE / "body").iterdir(), HERE / "swing.py"]:
    if f.is_file(): shutil.copy(f, APP)
(APP / "lessons.json").write_text(json.dumps({k: True for k in a.lessons.split(",") if k}))
SHA = hashlib.sha256(b"".join(p.name.encode() + p.read_bytes() for p in sorted(APP.iterdir()) if p.is_file())).hexdigest()[:16]

os.chdir(OUT)
sys.path[:0] = [str(E / "bench/robocasa"), str(H), str(H / "kit"), str(HERE)]
import numpy as np
import yaml
yaml.safe_load = lambda f: yaml.load(f, Loader=yaml.CSafeLoader)       # same result, halves loading
import mujoco
import world
import house


s_doing = s_mode = None                         # the job the body says it is on, and whether it is walking there


class Clock:                                    # the world's clock is simulated time
    ticks = 0
    def monotonic(self): return self.ticks * .002
    def __getattr__(self, k): return getattr(time, k)


clock = world.time = Clock()
builtins.IS_FLOOR = lambda n: bool(re.fullmatch(r"floor_(\d+_)?room_main", n))      # the harness's floor fix only knows the names of layouts 1 to 10
for name, folder in (("floor", H / "kit"), ("spawn", H / "kit"), ("observe_world", H)):
    src, k = re.subn(r'(\b\w+) == "floor_room_main"', r"IS_FLOOR(\1)", (folder / f"{name}.py").read_text()); assert k == 1, (name, k)
    mod = importlib.util.module_from_spec(importlib.util.spec_from_file_location(name, folder / f"{name}.py"))
    sys.modules[name] = mod; exec(compile(src, str(folder / f"{name}.py"), "exec"), mod.__dict__)
import observe_world as ow
ow.time = clock


def head_only(self):                            # the body reads no other panel, and forgets what it saw on a walk or at the hoop: no new picture then
    if s_doing == "Shoot" or s_mode in ("go", "leave"):
        return self.retina.publish(self.last_frame)
    self._renderer.update_scene(self.env.sim.data._data, camera=self.head_cam, scene_option=self._vopt)
    f = np.zeros((self.panel_h, self.panel_w * self.n_panels, 3), np.uint8); f[:, :self.panel_w] = self._renderer.render()
    self.last_frame = f; self.retina.publish(f)


world.RoboCasaG1World._render_retina = head_only
SITE = json.loads((HERE / "sites.json").read_text())[str(a.layout)]
house.House.hoop = dict(pos=tuple(SITE["hoop"][:2]), yaw=SITE["hoop"][2])


class Referee:
    """Keeps the ball, hands it over, and says what is true. Its verdicts use nothing the body claims."""
    HELD = 500                                  # ticks in a row, as in the champion's runs

    def __init__(self, w):
        self.w, self.env = w, w.env
        m = self.m = w.env.sim.model._model; self.d = w.env.sim.data._data
        self.q, self.v = int(m.joint("ball").qposadr[0]), int(m.joint("ball").dofadr[0])
        self.palm = m.body("robot0_right_wrist_yaw_link").id
        self.ring = np.array(self.env.hoop_at["centre"])
        self.made = self.asked = self.shots = 0
        self.last, self.run, self.held, self.log = None, {}, {}, []
        self.now = {j: self.env.judge(j) for j in house.JOBS}
        self.at_start = dict(self.now)

    def hand_over(self, bet):
        """Asked for (bet take_ball), the ball is held in the open hand from 0.8 s until the fingers have closed."""
        self.asked = self.asked + 1 if bet == "take_ball" else 0
        if 400 < self.asked < 650:
            R = self.d.xmat[self.palm].reshape(3, 3)
            self.d.qpos[self.q:self.q + 3] = self.d.xpos[self.palm] + R @ [.10, .05, 0.]
            self.d.qvel[self.v:self.v + 6] = 0; self.d.qvel[self.v:self.v + 3] = self.d.qvel[self.w.mmap["base_qvel_adr"]:][:3]
        self.shots += self.asked == 650

    def look(self, s, doing):
        p = self.d.qpos[self.q:self.q + 3].copy()
        if self.last is not None and self.last[2] >= self.ring[2] > p[2]:
            k = (self.last[2] - self.ring[2]) / (self.last[2] - p[2])
            x = self.last + k * (p - self.last)
            if np.linalg.norm(x[:2] - self.ring[:2]) < house.RING["radius"]:
                self.made += 1; self.log.append(dict(tick=s["tick"], basket=self.made)); print("basket", self.made, "tick", s["tick"], flush=True)
        self.last = p
        for i, j in enumerate(house.JOBS):
            if j == doing or s["tick"] % 10 == i:
                self.now[j] = self.env.judge(j)
        if s["body"]["valid"]:
            for j, on in self.now.items():
                self.run[j] = self.run.get(j, 0) + 1 if on else 0
                fair = j != "CloseDrawer" or "OpenDrawer" in self.held       # a drawer never opened is not one that was closed
                if self.run[j] == self.HELD and fair and j not in self.held:
                    self.held[j] = s["tick"]; self.log.append(dict(tick=s["tick"], held=j)); print("held", j, "tick", s["tick"], flush=True)
        s["jobs"], s["ball"] = dict(self.now), dict(pos=[round(float(c), 4) for c in p], made=self.made)


REPERTOIRE = dict(
    Shoot="shoot at the hoop; \"n\" is how many baskets to make", PickPlaceCounterToSink="put the food that lies on the counter into the sink",
    TurnOnSinkFaucet="turn on the tap", TurnOnMicrowave="start the microwave (a meal is already in it; its door must be closed)", StartCoffeeMachine="start the coffee machine (a mug is under it)",
    OpenCabinet="open the wall cabinet", OpenDrawer="open the top drawer", CloseDrawer="close the top drawer", OpenMicrowave="open the microwave door (this also stops it)")


class Mind:
    """The slow loop: whoever answers the letters. It sees words and outcomes, never motors."""
    def __init__(self):
        self.n, self.diary, self.words = 0, [], []
        (OUT / "mind").mkdir(exist_ok=True)

    def ask(self, why, s):
        self.n += 1
        jobs = [j for j, on in ref.now.items() if on]
        letter = f"""# You are the mind of a humanoid robot in a kitchen that also has a basketball hoop.

You were told: "{a.say or STORY['say']}"

Why you are awake: {why}
Time so far: {w.total_ticks * .002:.0f} s of {a.cap_s:.0f}. Baskets made: {ref.made} of {ref.shots} throws. True right now: {', '.join(jobs) or 'nothing yet'}.

What your body can do (nothing else; each step walks there by itself and tries several ways):
""" + "\n".join(f"- {k}: {v}" for k, v in REPERTOIRE.items()) + f"""

What happened so far:
""" + ("\n".join("- " + json.dumps(e) for e in self.diary) or "- nothing, you just got up") + f"""

Answer with JSON in plan-{self.n}.json: {{"say": "what you tell the person", "steps": [{{"do": "...", "n": 5}}, ...]}}
The steps replace what was left of the old plan. An empty list ends the outing.
"""
        (OUT / f"mind/letter-{self.n}.md").write_text(letter); print(f"mind: letter {self.n} ({why})", flush=True)
        f = OUT / f"mind/plan-{self.n}.json"
        for _ in range(7200):
            if f.exists(): break
            time.sleep(.5)
        else: raise TimeoutError("the mind did not answer")
        time.sleep(.2); got = json.loads(f.read_text())
        self.words.append(dict(tick=s["tick"], why=why, say=got.get("say", ""), steps=got["steps"])); print("mind says:", got.get("say"), flush=True)
        if got["steps"]:
            (OUT / f"state/inbox/plan-{self.n}.jsonl").write_text(json.dumps(dict(name="story.plan", payload=dict(steps=plan(got, ref.env.places), now=True))) + "\n")
        return bool(got["steps"])


def plan(story, places):
    """The story's steps with the floor plan filled in."""
    lang = w.lang
    return [{**s, "at": SITE["spot"], "hoop": SITE["hoop"][:2]} if s["do"] == "Shoot" else {**s, "at": list(places[s["do"]]), "lang": lang} for s in story["steps"]]


w = world.RoboCasaG1World(tasks=["House"], seed=a.seed, layout_id=a.layout, style_id=a.style if a.style is not None else a.layout, duration_s=a.cap_s,
                          retina_path="view/retina/retina.bin", retina_state_path="/live/retina/retina.bin", spec_path="view/spec.json", render_every=50, rt_scale=0.)
ref = Referee(w)
box = ["bwrap", "--unshare-all", "--die-with-parent", "--ro-bind", "/usr", "/usr", "--symlink", "usr/bin", "/bin", "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
       "--tmpfs", "/tmp", "--proc", "/proc", "--dev", "/dev", "--clearenv", "--setenv", "HOME", "/tmp", "--setenv", "PATH", "/usr/local/bin:/usr/bin",
       "--setenv", "PYTHONPATH", "/app:/kit", "--setenv", "PYTHONDONTWRITEBYTECODE", "1", "--setenv", "SELF_HOME", "/state", "--ro-bind", str(H / "kit"), "/kit",
       "--ro-bind", str(APP), "/app", "--bind", str(OUT / "state"), "/state", "--ro-bind", str(OUT / "view/spec.json"), "/run/robot/spec.json", "--dir", "/live",
       "--ro-bind", str(OUT / "view/retina"), "/live/retina", "--chdir", "/app", "python3", "-B", "/app/servo.py"]
servo = subprocess.Popen(box, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=open("private/servo.err", "wb"))
(OUT / "plan.json").write_text(json.dumps(dict(story=STORY["say"], steps=plan(STORY, ref.env.places), places=ref.env.places, site=SITE), indent=1))
t0, film, bets, bet, ended, falls_in = time.time(), [], [], None, False, {}
steps, mind, waiting = [], Mind() if a.mind else None, False


def receipt(reason):
    jobs = [s["do"] for s in STORY["steps"] if s["do"] != "Shoot"]
    n = sum(s.get("n", 1) for s in STORY["steps"] if s["do"] == "Shoot")
    got = [j for j in jobs if j in ref.held]
    r = dict(layout=a.layout, seed=a.seed, lessons=a.lessons, body_sha=SHA, reason=reason, baskets=ref.made, baskets_wanted=n, shots=ref.shots, jobs_held=len(got), jobs=len(jobs),
             missing=[j for j in jobs if j not in got], whole_story=ref.made >= n and len(got) == len(jobs), falls=w.fall_count, falls_in=falls_in, invalid=w.invalid_ticks,
             sim_s=round(w.total_ticks * .002, 1), real_s=round(time.time() - t0), hz=round(w.total_ticks / max(1e-6, time.time() - t0)), log=ref.log, steps=steps, story=a.say or STORY["say"], mind=mind and mind.words)
    Path("receipt.json").write_text(json.dumps(r, indent=1)); return r


reason = "cap"
try:
    while w.total_ticks * .002 < a.cap_s:
        f0 = w.fall_count
        ref.hand_over(bet)
        s = w.step(); clock.ticks += 1
        doing = s_doing
        ref.look(s, doing)
        if w.fall_count > f0: falls_in[doing or "start"] = falls_in.get(doing or "start", 0) + 1
        if clock.ticks == 600 and not a.mind:                              # the servo reads its inbox once a second
            (OUT / "state/inbox/plan.jsonl").write_text(json.dumps(dict(name="story.plan", payload=dict(steps=plan(STORY, ref.env.places)))) + "\n")
        if clock.ticks % 20 == 0: film.append(ref.d.qpos.astype(np.float32))
        if clock.ticks % 5000 == 0:
            r = receipt("running"); print(json.dumps({k: r[k] for k in ("sim_s", "hz", "baskets", "shots", "jobs_held", "falls")} | dict(bet=bet, at=s["body"]["pelvis_pos"])), flush=True)
            np.save("private/film.npy", np.array(film))
        servo.stdin.write((json.dumps(s, separators=(",", ":")) + "\n").encode()); servo.stdin.flush()
        line = servo.stdout.readline()
        if not line: reason = "servo_died"; break
        out = json.loads(line); b = out.get("bet") or {}; bet, s_doing, s_mode = b.get("id"), b.get("doing"), b.get("mode")
        said = b.get("said") or []; steps += said
        for e in said: print("body:", json.dumps(e), flush=True)
        if mind:
            mind.diary += said
            waiting = waiting and not any(e["what"] == "story.start" for e in said)       # a new plan takes up to a second to arrive
            bad = [e for e in said if e.get("outcome") in ("later", "failed")]
            if clock.ticks == 600 or not waiting and (bad or b.get("ended")):
                why = "you have just been spoken to" if clock.ticks == 600 else f"{bad[0]['do']} did not work" if bad else "every step of the plan is done"
                if not mind.ask(why, s): reason = "the mind is satisfied"; break
                waiting = True
        if b.get("ended"): ended = ended or w.total_ticks
        if bet != (bets[-1][1] if bets else None): bets.append((w.total_ticks, bet, s_doing))
        if b.get("act"): w.apply_command(b["act"])
        if ended and not a.mind: reason = "story_over"; break
except Exception as exc:
    import traceback; traceback.print_exc()
    reason = f"error: {type(exc).__name__}: {exc}"
finally:
    servo.kill(); np.save("private/film.npy", np.array(film)); Path("private/bets.json").write_text(json.dumps(bets))
    print(json.dumps(receipt(reason)))
