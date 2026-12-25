#!/usr/bin/env python3
"""Is a practice scene what the plain benchmark builds, and does it start undone?   world_check.py OUT.jsonl TASK,TASK KITCHEN,KITCHEN [SCENE]

For each scene: the model as RoboCasa made it against the model the judge plays (friction, weights, joints, motors, options), the task's state
after the one second in which the world settles and after three more seconds with a limp robot, a hash of the start, and the biggest overlap of
the robot with furniture. Run it twice in separate processes to see whether a scene is always the same.
"""
import hashlib
import json
import os
import sys
import tempfile
import time
from pathlib import Path

E = Path(os.environ.get("EMBODY", "/home/user/embody"))
os.environ.setdefault("MUJOCO_GL", "egl")
out, tasks, kitchens = Path(sys.argv[1]).resolve(), sys.argv[2].split(","), [int(k) for k in sys.argv[3].split(",")]
scene = int(sys.argv[4]) if len(sys.argv) > 4 else 1000
sys.path[:0] = [str(E / "bench/swarm/loop/kit/kitchen")]
import play
sys.path.insert(0, str(Path(__file__).resolve().parent))
import plain as plain_scene
assert not set(kitchens) - set(play.PRACTICE), "practice kitchens only"

VISIT = E / "bench/swarm/kitchens/setup/visit.py"
text = VISIT.read_text().split("style = a.style if a.style")[0]        # the frozen visit up to where it builds its world
tmp = tempfile.mkdtemp(prefix="check-")
sys.argv = [str(VISIT), "--body", str(E), "--out", tmp, "--layout", "1"]
exec(compile(text, str(VISIT), "exec"))
world.RoboCasaG1World._render_retina = lambda self: None
world.mujoco.Renderer = lambda *a, **k: None        # no pictures: 1 GB instead of 4, and the same start
plain_scene.without_textures()
make = world.robosuite.make
world.robosuite.make = lambda *a, **k: make(*a, **dict(k, has_offscreen_renderer=os.environ.get('OFFSCREEN') == '1'))

FIELDS = ("geom_friction", "geom_solref", "geom_solimp", "geom_margin", "geom_contype", "geom_conaffinity", "geom_size", "geom_pos", "body_mass", "body_inertia",
          "dof_damping", "dof_frictionloss", "dof_armature", "jnt_range", "jnt_stiffness", "jnt_actfrcrange", "actuator_forcerange", "actuator_ctrlrange", "actuator_gainprm", "actuator_gear")
OPTS = ("timestep", "integrator", "cone", "solver", "impratio", "density", "viscosity", "iterations", "noslip_iterations", "gravity", "disableflags", "enableflags")
before, match = {}, world.match_base_sim_physics


def spy(m, *x, **k):
    before.update({f: getattr(m, f).copy() for f in FIELDS}, opt={o: np.array(getattr(m.opt, o)).tolist() for o in OPTS})
    return match(m, *x, **k)


world.match_base_sim_physics = spy


def state(e):
    n = type(e).__name__
    if n in ("OpenMicrowave", "OpenCabinet"):
        return {k: round(float(v), 4) for k, v in e.fxtr.get_joint_state(e, e.fxtr.door_joint_names).items()}
    if n == "OpenDrawer":
        return {k: round(float(v), 4) for k, v in (e.drawer if n == "OpenDrawer" else e.fxtr).get_door_state(env=e).items()}
    if n == "TurnOnSinkFaucet":
        return {k: v if isinstance(v, str) else round(float(v), 4) for k, v in e.sink.get_handle_state(env=e).items()}
    if n == "TurnOnMicrowave":
        return {"on": bool(e.microwave.get_state()["turned_on"])}
    if n == "StartCoffeeMachine":
        return {"on": bool(e.coffee_machine.get_state()["turned_on"])}
    return {"obj": [round(float(x), 3) for x in e.sim.data.body_xpos[e.obj_body_id["obj"]]]}


import mujoco


def pit(m, d, spot, grid=0.08, far=3.0):
    """Metres a robot must walk from `spot` before the floor ends: looking down from above, without passing furniture or walls. None: it doesn't."""
    hit, n = np.array([-1], dtype=np.int32), int(far / grid)

    def height(i, j):
        r = mujoco.mj_ray(m, d, np.array([spot[0] + i * grid, spot[1] + j * grid, 6.]), np.array([0., 0., -1.]), None, 1, robot, hit)
        return -9. if r < 0 else 6. - r

    robot = int(m.geom_bodyid[next(g for g in range(m.ngeom) if m.body(m.geom_bodyid[g]).name.startswith("robot0_"))])
    ways, seen = [(0., 0, 0)], {(0, 0)}
    while ways:
        ways.sort()
        far_, i, j = ways.pop(0)
        z = height(i, j)
        if z < -0.1:
            return round(far_, 2)
        if z > 0.06 and (i, j) != (0, 0) and far_ > 0.6:        # furniture; near the spot it may be the robot itself, lying there
            continue
        for a, b in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
            if (a, b) not in seen and max(abs(a), abs(b)) <= n:
                seen.add((a, b))
                ways.append((far_ + grid, a, b))
    return None


for kitchen in kitchens:
    for task in tasks:
        t0, before_opt = time.time(), None
        row = {"kitchen": kitchen, "task": task, "scene": scene}
        try:
            w = world.RoboCasaG1World(tasks=[task], seed=scene, layout_id=kitchen, style_id=kitchen, duration_s=9., retina_path=f"{tmp}/r.bin", retina_state_path="/x", spec_path=f"{tmp}/spec.json", render_every=50, rt_scale=0.0)
        except Exception as err:
            row["error"] = f"{type(err).__name__}: {err}"[:200]
        else:
            m, d, e = w.env.sim.model._model, w.env.sim.data._data, w.env
            name = lambda i: m.geom(i).name or m.body(m.geom_bodyid[i]).name
            row["changed"] = {}
            for f in FIELDS:
                now = getattr(m, f)
                rows = np.flatnonzero(np.abs(now - before[f]).reshape(len(now), -1).max(axis=1) > 1e-9) if len(now) else []
                if len(rows):
                    row["changed"][f] = [len(rows), sorted({name(i) for i in rows} if f.startswith("geom") else map(str, rows))[:4]]
            row["opt"] = {o: [before["opt"][o], np.array(getattr(m.opt, o)).tolist()] for o in OPTS if np.any(np.array(before["opt"][o]) != np.array(getattr(m.opt, o)))}
            row["start"] = hashlib.sha256(d.qpos.tobytes() + d.qvel.tobytes() + m.geom_friction.tobytes() + m.body_mass.tobytes()).hexdigest()[:16]
            row["at_start"], row["done_at_start"] = state(e), bool(e._check_success())
            own = {f"{k}": round(float(v), 3) for k, v in zip(("robot_kg",), [sum(m.body_mass[i] for i in range(m.nbody) if m.body(i).name.startswith(("robot0_", "gripper0_")))])}
            row.update(own)
            row["spawn"], row["pit_m"] = [round(float(x), 2) for x in d.qpos[w.mmap["base_qpos_adr"]:][:2]], pit(m, d, d.qpos[w.mmap["base_qpos_adr"]:][:2])
            done, deep, who = 0, 0., ""
            for _ in range(1500):
                w.step(); done += bool(e._check_success())
                for i in range(d.ncon):
                    c = d.contact[i]
                    a_, b_ = (m.body(m.geom_bodyid[g]).name for g in (c.geom1, c.geom2))
                    r = [x.startswith(("robot0_", "gripper0_")) for x in (a_, b_)]
                    if r[0] != r[1] and -c.dist > deep and not any("floor" in x for x in (a_, b_)):
                        deep, who = -c.dist, f"{a_} {b_}"
            row.update(after=state(e), done_ticks=done, invalid=w.invalid_ticks, overlap_mm=round(1000 * deep, 1), overlap=who, speed=round(float(np.abs(d.qvel).max()), 2))
            w.env.close()
        row["s"] = round(time.time() - t0, 1)
        with open(out, "a") as f:
            f.write(json.dumps(row) + "\n")
