#!/usr/bin/env python3
"""Practise one reach again and again without waking the robot up each time.

    pullbench.py KITCHEN BODY JOBS_DIR [--seed 1377] [--task OpenCabinet]

Loads the scene with the frozen visit.py's own world, lets BODY get up, look and walk to its stance, and stops one tick before the hand moves.
Then every JOBS_DIR/*.json {"id", "body", "kitchen", "s", "wait", "choice", "out"} is played by a forked copy of the whole world, with tasks.py, manip.py,
pickplace.py and skills.json taken from that job's body. `wait` ticks of quiet standing first give another sample of the same reach.
OUT/ID.json gets the door angles and touches every 50 ticks; the body never sees them. A practice tool: scores come from whole trials.
"""
import argparse, importlib, json, os, subprocess, sys, time, traceback
from pathlib import Path
os.environ.update(MUJOCO_GL="egl", LP_NUM_THREADS="0", PYTHONDONTWRITEBYTECODE="1")     # a renderer without threads survives a fork
sys.dont_write_bytecode = True
ap = argparse.ArgumentParser(); ap.add_argument("kitchen", type=int); ap.add_argument("body"); ap.add_argument("jobs")
ap.add_argument("--seed", type=int, default=1377); ap.add_argument("--task", default="OpenCabinet"); ap.add_argument("--workers", type=int, default=2)
a = ap.parse_args()
assert a.kitchen % 6, "held out"
EMBODY = Path(os.environ.get("EMBODY", "/home/user/embody")); ROUNDS = Path(__file__).resolve().parents[2]
BODY, JOBS = Path(a.body).resolve(), Path(a.jobs).resolve()
home = Path(f"/tmp/bench-{a.kitchen}-{a.seed}-{os.getpid()}"); home.mkdir()
one = (ROUNDS / "Q13-kitchen-track/candidate/kitchen/one_task.py")
ns = {"__name__": "bench", "__file__": str(one)}; exec(compile(one.read_text().split("text = VISIT.read_text()")[0], str(one), "exec"), ns)
text = ns["VISIT"].read_text(); at = "style = a.style if a.style is not None else a.layout\n"
sys.argv = [str(ns["VISIT"]), "--body", str(BODY), "--layout", str(a.kitchen), "--seed", str(a.seed), "--tasks", a.task, "--cap-s", "9999", "--out", str(home)]
g = {"__name__": "visit", "__file__": str(ns["VISIT"]), "PATCH": ns["patch"]}
exec(compile(text.replace(at, "PATCH(world, ow); " + at).split("box = [")[0], str(ns["VISIT"]), "exec"), g)
w, ow, clock, world = g["w"], g["ow"], g["clock"], g["world"]
import mujoco, numpy as np
sys.path.insert(0, str(EMBODY / "bench/kitchen60/harness/fresh60/kit")); sys.path.insert(0, str(BODY))
os.environ["RETINA_PATH"] = str(home / "view/retina/retina.bin")
import robot_core
robot_core.SPEC_PATHS = (str(home / "view/spec.json"),)
from motor import Body
body = Body(); rung = body.ctx.modules["task"]
MINE = ("tasks", "manip", "pickplace")


def tick(body, say):
    s = json.loads(json.dumps(w.step())); clock.ticks += 1
    body.observe(s, None)
    st = body.loop.tick(s, body.propose); body.after_step(st, None)
    act = (st["bet"] or {}).get("act")
    if act: w.apply_command(json.loads(json.dumps(act)))
    for r in st["result"] or (): say({"tick": s["tick"], "result": {k: r[k] for k in ("id", "kept", "role", "failed")}})
    for e in body.pop_events(): say({"tick": s["tick"], **e})
    return s, st


ready, real = [], rung.propose
def held_back(state):
    r = rung
    if r.acting is None and not r.leaving and r.phase == "APPROACH" and r.choice and r.ctx.bus.aligned and r.quiet >= sys.modules["tasks"].SETTLE:
        ready.append(1); return None
    return real(state)
rung.propose = held_back
t0 = time.time()
while not ready and w.total_ticks < 45000: s, st = tick(body, lambda e: None)
print(json.dumps(dict(kitchen=a.kitchen, ready=bool(ready), sim_s=w.total_ticks * .002, real_s=round(time.time() - t0, 1), choice=(rung.choice or {}).get("id"),
      door=getattr(rung, "door", None), frame=rung._frame_list())), flush=True)
if not ready: sys.exit(1)


def play(job):
    out = Path(job["out"]); out.mkdir(parents=True, exist_ok=True); sys.stdout = sys.stderr = open(out / f"{job['id']}.txt", "w")
    mine = home / f"child-{os.getpid()}"; mine.mkdir()
    w.retina = world.DualRetinaWriter(str(mine / "r.bin"), width=w.retina.w, height=w.retina.h); w.retina.seq = body.ctx.eye.seq
    eye = body.ctx.eye; eye.path = str(mine / "r.bin"); eye.net = None; eye.wait = 0
    for m in MINE: sys.modules.pop(m, None)
    sys.path.insert(0, job["body"]); T = importlib.import_module("tasks")
    keep = {k: v for k, v in rung.__dict__.items() if k not in ("pool", "servo", "propose", "ctx", "events", "choice")}
    new = T.TaskRung(body.ctx); new.__dict__.update(keep); body.ctx.modules["task"] = new
    if job.get("choice"): new.choice = next(x for x in new.pool[a.task] if x["id"] == job["choice"])
    m, d, f = w.env.sim.model._model, w.env.sim.data._data, w.env.fxtr
    J = [i for i in range(m.njnt) if m.joint(i).name in f.door_joint_names]; hx = [d.xanchor[i][:2].copy() for i in J]
    names = {i: m.body(i).name for i in range(m.nbody)}; pel = w.mmap["pelvis_body_id"]; root = [int(m.body_rootid[i]) for i in range(m.nbody)]; me = root[pel]
    rows, ev, held, start, attempts, wait = [], [], 0, w.total_ticks, 0, job.get("wait", 0); new.quiet = T.SETTLE - wait if wait else new.quiet
    fell = w.fall_count; prof = job.get("prof") and __import__("cProfile").Profile()
    if prof: prof.enable()
    if job.get("blind", True): world.RoboCasaG1World._render_retina = lambda self: None      # one reach needs no eye, and pictures cost a third of the time
    while w.total_ticks - start < job["s"] * 500:
        s, st = tick(body, ev.append)
        if s["tick"] % 50 == 0:
            touch = set()
            for c in range(d.ncon):
                x, y = (int(m.geom_bodyid[q]) for q in d.contact[c].geom)
                if (root[x] == me) != (root[y] == me):
                    p, q = (x, y) if root[x] == me else (y, x)
                    if "ankle" not in names[p]: touch.add(names[p].replace("robot0_", "").replace("gripper0_", "")[:24] + ">" + names[q][-26:])
            sv = new.servo
            rows.append(dict(t=round((s["tick"] - start) * .002, 2), deg=[round(float(np.degrees(abs(d.qpos[m.jnt_qposadr[i]]))), 1) for i in J], seg=sv.i if new.acting or new.leaving else None,
                act=new.acting or (new.leaving and "withdraw") or new.phase, hand=sv.side if sv.skill else None, at=[round(v, 3) for v in sv.meas] if sv.skill else None, ref=getattr(sv, 'p_ref', None) and [round(v, 3) for v in sv.p_ref],
                err=round(sv.err, 3) if sv.skill else None, force=[round(v, 1) for v in sv.force] if sv.skill else None, margin=round(s["derived"]["margin"], 3), pel=s["body"]["pelvis_pos"], ok=s["task"]["success"], touch=sorted(touch)))
        held = held + 1 if s["task"]["success"] and s["body"]["valid"] else 0
        if held >= 500 or s["body"]["fallen"] or job.get("one", True) and any("result" in e and e["result"]["role"] == "attempt" for e in ev[-3:]): break
    if prof: prof.disable(); __import__("pstats").Stats(prof).sort_stats("tottime").print_stats(25)
    hinge = [rung.frame.into((*map(float, h), rung.frame.z)) for h in hx]
    (out / f"{job['id']}.json").write_text(json.dumps(dict(job, held=held >= 500, took=round((w.total_ticks - start) * .002, 1), falls=w.fall_count - fell, peak=[max(r["deg"][i] for r in rows) for i in range(len(J))],
        end=rows[-1]["deg"], hinge=[[round(v, 3) for v in h] for h in hinge], names=[m.joint(i).name[-14:] for i in J], events=ev, rows=rows)))


kids = {}
while not (JOBS / "stop").exists():
    for p in [p for p in kids if os.waitpid(p, os.WNOHANG)[0]]: kids.pop(p)
    todo = [p for p in sorted(JOBS.glob("*.json"))]
    for p in todo:
        try: job = json.loads(p.read_text())
        except ValueError: continue
        if job["kitchen"] != a.kitchen or len(kids) >= a.workers: continue
        p.unlink(); pid = os.fork()
        if pid == 0:
            try: play(job)
            except BaseException: traceback.print_exc(); Path(job["out"], job["id"] + ".json").write_text(json.dumps(dict(job, error=traceback.format_exc()[-1500:])))
            sys.stdout.flush(); os._exit(0)
        kids[pid] = job["id"]
    time.sleep(.3)
subprocess.run(["rm", "-rf", str(home)])
