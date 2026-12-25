#!/usr/bin/env python3
"""One door, many hands: walk up to it once, then let several bodies reach for it, each in a forked copy of the world.

    reach.py TASK LAYOUT STYLE SCENE BASE_BODY OUT NAME=BODY[:MOTION][@SHIFT] ... [--waits 0,40] [--sim-s 70] [--tries 1] [--jobs 3] [--eye]

BASE_BODY gets up, looks and walks to its stance. One tick before its hand moves the world is copied, once per NAME and per entry of `waits` (ticks of quiet standing first: another
sample of the same reach). tasks.py, manip.py, outcome.py, rethink.py, pickplace.py and skills.json come from the named body; MOTION forces its first choice; SHIFT puts the standing robot, and the stance it holds, that
many metres to the side of the door's hinge (of the right, when it has none): what a neighbour in the way does to a stance. A copy ends when the task
is held, the robot falls, or `tries` attempts are over. OUT/NAME-wN.json gets the result, joint positions and touches; the body never sees them.
Without --eye the pictures stop, which is quicker and enough for one try. A practice tool after Q18's pullbench.py: scores come from whole visits."""
import argparse
import importlib
import json
import os
import subprocess
import sys
import time
import traceback
from pathlib import Path

os.environ.update(MUJOCO_GL="egl", LP_NUM_THREADS="0", PYTHONDONTWRITEBYTECODE="1")     # a renderer without threads survives a fork
sys.dont_write_bytecode = True
import split  # noqa: E402

ap = argparse.ArgumentParser()
for x in ("task", "layout", "style", "scene", "base", "out"):
    ap.add_argument(x)
ap.add_argument("bodies", nargs="+")
ap.add_argument("--waits", default="0"); ap.add_argument("--sim-s", type=float, default=70.0); ap.add_argument("--tries", type=int, default=1)
ap.add_argument("--jobs", type=int, default=3); ap.add_argument("--eye", action="store_true"); ap.add_argument("--closed-is-open", action="store_true", help="the final comparison is over")
a = ap.parse_args()
layout, style = int(a.layout), int(a.style)
assert {layout, style} <= set(split.FREE) and (a.closed_is_open or layout == style or layout not in split.CLOSED["layouts"] or style not in split.CLOSED["styles"]), "not a tuning door"
EMBODY = Path(os.environ.get("EMBODY", "/home/user/embody")); ROUNDS = Path(__file__).resolve().parents[2]
BODY, OUT = Path(a.base).resolve(), Path(a.out).resolve(); OUT.mkdir(parents=True, exist_ok=True)
home = Path(f"/tmp/reach-{os.getpid()}"); home.mkdir()
sys.path.insert(0, str(ROUNDS / "Q13-kitchen-track/candidate/kitchen"))
import play as track  # noqa: E402

BODY = Path(track.ready(BODY, home)).resolve()          # builds the nets' C files
one = ROUNDS / "Q13-kitchen-track/candidate/kitchen/one_task.py"
ns = {"__name__": "bench", "__file__": str(one)}; exec(compile(one.read_text().split("text = VISIT.read_text()")[0], str(one), "exec"), ns)
text = ns["VISIT"].read_text(); at = "style = a.style if a.style is not None else a.layout\n"
sys.argv = [str(ns["VISIT"]), "--body", str(BODY), "--layout", str(layout), "--style", str(style), "--seed", a.scene, "--tasks", a.task, "--cap-s", "9999", "--out", str(home)]
g = {"__name__": "visit", "__file__": str(ns["VISIT"]), "PATCH": ns["patch"]}
exec(compile(text.replace(at, "PATCH(world, ow); " + at).split("box = [")[0], str(ns["VISIT"]), "exec"), g)
w, clock, world = g["w"], g["clock"], g["world"]
import mujoco  # noqa: E402

sys.path.insert(0, str(EMBODY / "bench/kitchen60/harness/fresh60/kit")); sys.path.insert(0, str(BODY))
os.environ["RETINA_PATH"] = str(home / "view/retina/retina.bin")
import robot_core  # noqa: E402

robot_core.SPEC_PATHS = (str(home / "view/spec.json"),)
from motor import Body  # noqa: E402

body = Body(); rung = body.ctx.modules["task"]
MINE = ("tasks", "manip", "pickplace", "outcome", "rethink", "feel")
m, d = w.env.sim.model._model, w.env.sim.data._data
fixture = next(getattr(w.env, n) for n in ("fxtr", "sink", "drawer", "microwave") if getattr(w.env, n, None) is not None)
JOINTS = [i for i in range(m.njnt) if m.joint(i).name.startswith(fixture.name) and m.jnt_type[i] != mujoco.mjtJoint.mjJNT_FREE and ("handle_joint" in m.joint(i).name or a.task != "TurnOnSinkFaucet")]


def tick(b, say):
    s = json.loads(json.dumps(w.step())); clock.ticks += 1
    b.observe(s, None)
    st = b.loop.tick(s, b.propose); b.after_step(st, None)
    act = (st["bet"] or {}).get("act")
    if act:
        w.apply_command(json.loads(json.dumps(act)))
    for r in st["result"] or ():
        say({"tick": s["tick"], "result": {k: r[k] for k in ("id", "kept", "role", "failed")}})
    for e in b.pop_events():
        say({"tick": s["tick"], **e})
    return s


ready, real = [], rung.propose


def held_back(state):
    if rung.acting is None and not rung.leaving and rung.phase == "APPROACH" and rung.choice and rung.ctx.bus.aligned and rung.quiet >= sys.modules["tasks"].SETTLE:
        ready.append(1)
        return None
    return real(state)


rung.propose = held_back
t0 = time.time()
door = dict(task=a.task, layout=layout, style=style, scene=int(a.scene))
while not ready and w.total_ticks < 30000:
    s = tick(body, lambda e: None)
    if s["tick"] % 1000 == 0:
        print(s["tick"], rung.phase, rung.name, rung.choice and rung.choice["id"], [round(v, 2) for v in s["body"]["pelvis_pos"]], w.fall_count, file=sys.stderr, flush=True)
print(json.dumps(dict(door, ready=bool(ready), sim_s=round(w.total_ticks * .002, 1), real_s=round(time.time() - t0, 1), falls=w.fall_count, choice=(rung.choice or {}).get("id"), frame=ready and rung._frame_list())), flush=True)


def play(name, source, motion, shift, wait):
    mine = home / f"child-{os.getpid()}"; mine.mkdir()
    w.retina = world.DualRetinaWriter(str(mine / "r.bin"), width=w.retina.w, height=w.retina.h); w.retina.seq = body.ctx.eye.seq
    eye = body.ctx.eye; eye.path = str(mine / "r.bin"); eye.net = None; eye.wait = 0
    for x in MINE:
        sys.modules.pop(x, None)
    sys.path.insert(0, source); T = importlib.import_module("tasks")
    own = ("pool", "servo", "propose", "ctx", "events", "choice", "ledger", "think")
    new = T.TaskRung(body.ctx); new.__dict__.update({k: v for k, v in rung.__dict__.items() if k not in own}); body.ctx.modules["task"] = new
    if motion:
        new.choice = next(x for x in new.pool[a.task] if x["id"] == motion)
    if shift:
        s, f = new.choice or rung.choice, rung.frame
        shift *= -1 if s.get("hinge") == "l" else 1
        dx, dy = f.turn_out(shift, 0.0)
        root = next(i for i in range(m.njnt) if m.jnt_type[i] == mujoco.mjtJoint.mjJNT_FREE and m.body_rootid[m.jnt_bodyid[i]] == m.body_rootid[w.mmap["pelvis_body_id"]])
        d.qpos[m.jnt_qposadr[root]] += dx; d.qpos[m.jnt_qposadr[root] + 1] += dy
        mujoco.mj_forward(m, d)
        new.choice = dict(s, stance=[s["stance"][0] + shift, *s["stance"][1:]])
    if wait:
        new.quiet = T.SETTLE - wait
    if not a.eye:
        world.RoboCasaG1World._render_retina = lambda self: None
    bodies = [m.body(i).name for i in range(m.nbody)]; root = m.body_rootid; me = root[w.mmap["pelvis_body_id"]]
    rows, events, held, start, fell, done, over, burst = [], [], 0, w.total_ticks, w.fall_count, 0, 0, None
    while w.total_ticks - start < a.sim_s * 500 and over < 600:                # a task done with the last try still has to stay done for a second
        seen = len(events)
        s = tick(body, events.append)
        done += sum("result" in e and e["result"]["role"] == "attempt" for e in events[seen:])
        over += done >= a.tries
        if burst is None and d.nefc and abs(d.efc_force).max() > 2e4:         # no arm can press like that: the simulator's contacts blew up
            burst = [round((w.total_ticks - start) * .002, 2), round(float(abs(d.efc_force).max())), new.servo.i if new.acting else new.phase]
        if s["tick"] % 20 == 0:
            touch = set()
            for c in range(d.ncon):
                x, y = (int(m.geom_bodyid[q]) for q in d.contact[c].geom)
                if (root[x] == me) != (root[y] == me):
                    p, q = (x, y) if root[x] == me else (y, x)
                    if "ankle" not in bodies[p]:
                        touch.add(bodies[p].replace("robot0_", "").replace("gripper0_", "")[:24] + ">" + bodies[q][-26:])
            sv = new.servo
            rows.append(dict(t=round((s["tick"] - start) * .002, 2), q=[round(float(d.qpos[m.jnt_qposadr[i]]), 3) for i in JOINTS], seg=sv.i if new.acting or new.leaving else None, act=new.skill["id"] if new.acting else new.leaving and "withdraw" or new.phase,
                             at=[round(v, 3) for v in sv.meas] if sv.skill else None, force=[round(v, 1) for v in sv.force] if sv.skill else None, margin=round(s["derived"]["margin"], 3), ok=s["task"]["success"], touch=sorted(touch)))
        held = held + 1 if s["task"]["success"] and s["body"]["valid"] else 0
        if held >= 500 or w.fall_count > fell:
            break
    r = dict(door, name=name, wait=wait, held=held >= 500, took=round((w.total_ticks - start) * .002, 1), falls=w.fall_count - fell, tries=done, burst=burst, joints=[m.joint(i).name[len(fixture.name):] for i in JOINTS],
             peak=[max((x["q"][k] for x in rows), key=abs, default=0) for k in range(len(JOINTS))])
    (OUT / f"{name}-w{wait}.json").write_text(json.dumps(dict(r, frame=new._frame_list(), events=events, rows=rows)))
    print(json.dumps(r), flush=True)


running = set()
for wait, spec in ((x, y) for x in map(int, a.waits.split(",")) for y in a.bodies if ready):
    name, source = spec.split("=", 1); source, _, shift = source.partition("@"); source, _, motion = source.partition(":")
    pid = os.fork()                                     # copies share the memory of the loaded scene
    if not pid:
        try:
            play(name, str(Path(source).resolve()), motion, float(shift or 0), wait)
        except BaseException:
            traceback.print_exc()
            print(json.dumps(dict(door, name=name, wait=wait, error=traceback.format_exc()[-300:])))
        sys.stdout.flush(); os._exit(0)
    running.add(pid)
    if len(running) >= a.jobs:
        running.discard(os.wait()[0])
while running:
    running.discard(os.wait()[0])
subprocess.run(["rm", "-rf", str(home)])
