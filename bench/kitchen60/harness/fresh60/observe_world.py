"""True 500 Hz RoboCasa G1 world wrapper with read-only contact audit + outward clip-reset guard."""
import json
import sys
import time
from pathlib import Path

import mujoco
import numpy as np

sys.path.insert(0, str(Path.home() / "embody-hand-lab/bench/robocasa"))
import world
sys.path.insert(0, str(Path(__file__).resolve().parent / "kit"))
import floor
import spawn

# Run both MuJoCo physics and the control/observation loop at 500 Hz (DT = 2 ms).
world.SIM_HZ = 500
world.CTRL_HZ = 500
world.DT = 1.0 / 500.0

# Outward simulator-clipping floor reset guard (robot-only; kitchen state & score untouched).
CLIP_PEN_M = 0.022         # 22 mm solid penetration into a non-floor env geom (normal <5 mm, sink weld 42 mm)
CLIP_FORCE_N = 5000.0      # 5 kN non-floor contact force (sink weld was ~99 kN)
CLIP_HOLD_TICKS = 1500     # 3.0 s sustained at 500 Hz
CLIP_COOLDOWN_TICKS = 2500 # 5.0 s post-reset cooldown
RESET_FLAG = Path("private/reset_once.flag")
CLIP_LOG = Path("private/clip_resets.jsonl")

orig_load_task = world.RoboCasaG1World._load_task
orig_step = world.RoboCasaG1World.step
out = open("private/contacts.tsv", "w", buffering=65536)
cache = None
wrench = np.zeros(6)
_boot_t0_reset = False
_clip_ticks = 0
_clip_cooldown = 0


def outward_floor_reset(w, s, reason, pen_m, force_n, pair):
    """Reset ONLY the robot pose & velocity back to open-floor supine; leave kitchen & score untouched."""
    global _clip_ticks, _clip_cooldown
    m = w.env.sim.model._model
    d = w.env.sim.data._data
    bq = w.mmap["base_qpos_adr"]
    bv = w.mmap["base_qvel_adr"]
    qa = w.mmap["qpos_adr"]
    va = w.mmap["qvel_adr"]
    n_mot = len(qa)

    d.qpos[bq:bq + 7] = w._floor_spawn_qpos[bq:bq + 7]
    d.qpos[qa] = w._floor_spawn_qpos[qa]
    d.qvel[bv:bv + 6] = 0.0
    d.qvel[va] = 0.0
    zeros = np.zeros(n_mot, dtype=float)
    w.ctrl.set_motor_cmd(q=d.qpos[qa].copy(), dq=zeros, kp=zeros, kd=zeros, tau=zeros)
    mujoco.mj_forward(m, d)

    w._upright_streak_ticks = 0
    w._success_hold_ticks = 0
    w._nan_streak = 0
    w._recovery_cooldown = 25
    _clip_ticks = 0
    _clip_cooldown = CLIP_COOLDOWN_TICKS

    if isinstance(s, dict) and isinstance(s.get("body"), dict):
        s["body"]["valid"] = False
        s["body"]["invalid_reason"] = reason

    rec = {
        "tick": int(s.get("tick", 0)) if isinstance(s, dict) else 0,
        "t": float(s.get("t", 0.0)) if isinstance(s, dict) else 0.0,
        "ep": int(s.get("ep", 0)) if isinstance(s, dict) else 0,
        "task": (s.get("task") or {}).get("name", "") if isinstance(s, dict) else "",
        "reason": str(reason),
        "pen_mm": round(float(pen_m) * 1000.0, 2),
        "force_n": round(float(force_n), 2),
        "pair": list(pair) if pair is not None else None,
    }
    try:
        CLIP_LOG.parent.mkdir(parents=True, exist_ok=True)
        with CLIP_LOG.open("a", encoding="utf-8") as cf:
            cf.write(json.dumps(rec) + "\n")
            cf.flush()
    except OSError:
        pass
    print(
        f"[clip_reset] tick={rec['tick']} reason={reason} "
        f"pen_mm={rec['pen_mm']} force_n={rec['force_n']} pair={rec['pair']} "
        f"-> outward robot-only floor reset",
        file=sys.stderr,
        flush=True,
    )
    return rec


def update_clip_guard(w, s, max_pen, nonfloor_force, worst_pair, reset_flag=RESET_FLAG):
    """Update clip hysteresis counter and fire outward reset on operator flag or sustained weld."""
    global _clip_ticks, _clip_cooldown
    tick = int(s.get("tick", 0)) if isinstance(s, dict) else 0
    if tick % 50 == 0 and reset_flag.exists():
        try:
            reset_flag.unlink()
        except OSError:
            pass
        return outward_floor_reset(w, s, "operator_reset_once", max_pen, nonfloor_force, worst_pair)

    if _clip_cooldown > 0:
        _clip_cooldown -= 1
        return None

    clipped = (max_pen >= CLIP_PEN_M) or (nonfloor_force >= CLIP_FORCE_N)
    if clipped:
        _clip_ticks += 1
    else:
        _clip_ticks = max(0, _clip_ticks - 3)

    if _clip_ticks >= CLIP_HOLD_TICKS:
        return outward_floor_reset(w, s, "auto_clip", max_pen, nonfloor_force, worst_pair)
    return None


def load_task_500hz(w, task_idx):
    global _boot_t0_reset, _clip_ticks, _clip_cooldown
    _clip_ticks = 0
    _clip_cooldown = 0
    # RoboCasa's wrapper can silently switch layouts on its fifth construction
    # attempt. Never score a substituted kitchen or enter a protected one.
    make = world.robosuite.make
    def requested_only(*args, **kwargs):
        if (kwargs.get('layout_ids'), kwargs.get('style_ids')) != (w.layout_id, w.style_id):
            raise ValueError('layout/style substitution refused')
        env = make(*args, **kwargs)
        with open('private/scenes.jsonl','a') as f:
            print(json.dumps(dict(task=w.tasks[task_idx], layout=w.layout_id, style=w.style_id, seed=kwargs.get('seed'))),file=f)
        return env
    world.robosuite.make = requested_only
    try:
        orig_load_task(w, task_idx)
    finally:
        world.robosuite.make = make
    # Skip unused robosuite dict-obs recomputation; keep _post_action at 50 Hz (10 * 2 ms).
    w.env._get_observations = lambda force_update=False: {}
    w.env._update_observables = lambda force=False: None
    w.env.post_action_freq = 10
    # orig_load_task runs 50 zero-action settle ticks; run 450 more so total settle is 500 ticks (1.0 s).
    for _ in range(450):
        w.env.step(w._zero_act)
    w._floor_spawn_qpos = w.env.sim.data._data.qpos.copy()
    w._render_retina()
    if not _boot_t0_reset and getattr(w, "ep", 0) == 1:
        _boot_t0_reset = True
        w.t0 = time.monotonic()


holds = {}
last_task = None

def step_500hz(w):
    global cache, last_task
    s = orig_step(w)
    # The world score records first true, but only a verified 500-tick hold advances ep.
    task=s['task']['name']
    if task != last_task:
        last_task=task
        with open('private/episodes.jsonl','a') as f:
            print(json.dumps(dict(ep=s['ep'],task=task,tick=s['tick'],wall=s['t'])),file=f)
    if w.ep != s['ep'] and s['body']['valid'] and s['task']['success']:
        holds[task]=dict(tick=s['tick'],ep=s['ep'],wall=s['t'])
        p=Path('private/holds.tmp');p.write_text(json.dumps(holds));p.replace('holds.json')
    m = w.env.sim.model._model
    d = w.env.sim.data._data
    if cache is None or cache[0] is not m:
        pelvis = w.mmap["pelvis_body_id"]
        robot = set()
        names = {}
        for g in range(m.ngeom):
            body = int(m.geom_bodyid[g])
            b = body
            while b and b != pelvis:
                b = int(m.body_parentid[b])
            if b == pelvis:
                robot.add(g)
            names[g] = [m.geom(g).name, m.body(body).name, g in robot]
        floors = {
            g for g, (name, body, _) in names.items()
            if body == "floor_room_main" or name.startswith("floor_room_")
        }
        cache = (m, robot, w.mmap["l_foot_geoms"], w.mmap["r_foot_geoms"], floors)
        Path("private/geoms-" + str(s["ep"]) + ".json").write_text(json.dumps(names))
    _, robot, left, right, floors = cache
    v = [0.0, 0.0, 0.0, 0.0]
    nonfloor_force = 0.0
    support = set()
    max_pen = 0.0
    worst_pair = None
    for i in range(d.ncon):
        c = d.contact[i]
        g, h = int(c.geom1), int(c.geom2)
        if (g in robot) == (h in robot):
            continue
        if g not in robot:
            g, h = h, g
        if h not in floors:
            pen = max(0.0, -float(c.dist))
            if pen > max_pen:
                max_pen = pen
                worst_pair = (g, h)
        mujoco.mj_contactForce(m, d, i, wrench)
        force = max(0.0, float(wrench[0]))
        if g in left or g in right:
            j = (0 if g in left else 1) if h in floors and abs(c.frame[2]) > 0.9 else 2
        else:
            j = 3
        v[j] += force
        if h not in floors:
            nonfloor_force += force
        if j >= 2 and force > 1:
            support.add((g, h))
    update_clip_guard(w, s, max_pen, nonfloor_force, worst_pair)
    print(
        s["tick"], int(s["body"]["valid"]),
        *[round(a, 2) for a in v],
        ",".join(f"{i}:{j}" for i, j in sorted(support)) or "-",
        sep="\t", file=out,
    )
    if s["tick"] % 500 == 0:
        out.flush()
    return s


world.RoboCasaG1World._load_task = load_task_500hz
world.RoboCasaG1World.step = step_500hz

if __name__ == "__main__":
    try:
        world.main()
    finally:
        out.flush()
        out.close()
