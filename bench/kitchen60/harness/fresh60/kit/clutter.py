import math

import mujoco
import numpy as np
import track
import world
from robosuite.utils.mjcf_utils import array_to_string, new_body, new_geom, new_joint
from scipy.spatial.transform import Rotation

TASK = "ClutteredFloor"
KEEP_OUT = (-0.35, 0.0, 1.15)
WOOD, STEEL, CARD = [0.75, 0.6, 0.42, 1], [0.6, 0.63, 0.68, 1], [0.8, 0.55, 0.3, 1]


def slab(parent, name, size, pos, rgba, **kw):
    half = [x / 2 for x in size]
    parent.append(new_geom(name, "box", half, pos=pos, group=0, friction=[1, 0.005, 0.0001], condim=3, **kw))
    parent.append(new_geom(f"{name}_vis", "box", half, pos=pos, rgba=rgba, group=1, contype=0, conaffinity=0, mass=0))


def part(parent, name, pos, joint, axis, travel, start):
    b = new_body(name, pos=pos)
    b.append(new_joint(name=f"{name}_joint", type=joint, axis=axis, range=[0, travel], limited="true", damping=4.0 if joint == "slide" else 1.0,
                       frictionloss=3.0 if joint == "slide" else 0.5, armature=0.01, ref=0))
    parent.append(b)
    return b, (f"{name}_joint", start * travel)


def cabinet(root, n, rng):
    w, d, h, t = 0.6, 0.55, 0.9, 0.02
    for i, y in enumerate((-w / 2, w / 2)):
        slab(root, f"{n}_side{i}", [d, t, h], [-d / 2, y, h / 2], WOOD)
    slab(root, f"{n}_back", [t, w, h], [-d, 0, h / 2], WOOD)
    slab(root, f"{n}_top", [d, w, t], [-d / 2, 0, h], WOOD)
    joints, dw, dd, dh = [], w - 0.06, d - 0.08, 0.2
    for k, z in enumerate((0.17, 0.44, 0.71)):
        b, j = part(root, f"{n}_drawer{k}", [0, 0, z], "slide", [1, 0, 0], 0.42, rng.choice([0, 0, 0.5, 1.0]))
        slab(b, f"{n}_drawer{k}_front", [t, w - 0.03, dh + 0.03], [0.012, 0, 0], WOOD, mass=0.8)
        slab(b, f"{n}_drawer{k}_floor", [dd, dw, 0.012], [-dd / 2, 0, -dh / 2], WOOD, mass=0.6)
        for i, y in enumerate((-dw / 2, dw / 2)):
            slab(b, f"{n}_drawer{k}_wall{i}", [dd, 0.012, dh * 0.8], [-dd / 2, y, -0.02], WOOD, mass=0.3)
        joints.append(j)
    return joints


def flap(root, n, rng):
    slab(root, f"{n}_body", [0.55, 0.6, 0.86], [-0.3, 0, 0.43], STEEL)
    b, j = part(root, f"{n}_flap", [0.03, 0, 0.12], "hinge", [0, 1, 0], math.pi / 2, rng.choice([0.6, 1.0]))
    slab(b, f"{n}_flap_panel", [0.03, 0.58, 0.68], [0, 0, 0.35], STEEL, mass=5)
    return [j]


def door(root, n, rng):
    slab(root, f"{n}_body", [0.4, 0.5, 1.6], [-0.22, 0, 0.8], WOOD)
    b, j = part(root, f"{n}_door", [0.01, -0.25, 0.8], "hinge", [0, 0, -1], 2.4, rng.uniform(0.2, 1.0))
    slab(b, f"{n}_door_panel", [0.02, 0.48, 1.3], [0.012, 0.25, 0], WOOD, mass=4)
    return [j]


def table(root, n, rng):
    slab(root, f"{n}_top", [0.8, 1.1, 0.03], [0, 0, 0.73], WOOD)
    for i, (x, y) in enumerate(((-1, -1), (-1, 1), (1, -1), (1, 1))):
        slab(root, f"{n}_leg{i}", [0.05, 0.05, 0.715], [0.36 * x, 0.5 * y, 0.3575], WOOD)
    return []


def step(root, n, rng):
    h = rng.uniform(0.05, 0.25)
    slab(root, f"{n}_step", [0.35, 0.8, h], [0, 0, h / 2], STEEL)
    return []


def wall(root, n, rng):
    slab(root, f"{n}_wall", [0.1, 1.6, 1.8], [0, 0, 0.9], [0.85, 0.85, 0.82, 1])
    return []


def loose(root, n, rng):
    s = rng.uniform(0.18, 0.4, 3)
    root.append(new_joint(name=f"{n}_free", type="free"))
    slab(root, f"{n}_box", s, [0, 0, 0], CARD, mass=float(rng.uniform(1, 6)))
    root.set("pos", array_to_string([*map(float, root.get("pos").split()[:2]), s[2] / 2 + 0.002]))
    return []


KINDS = {cabinet: 0.75, flap: 0.75, door: 0.65, table: 0.75, step: 0.5, wall: 0.85, loose: 0.35}


class ClutteredFloor(track.Sprint10m):
    def _load_model(self):
        super()._load_model()
        rng = np.random.default_rng(self.seed if self.seed is not None else 0)
        order = [cabinet, flap, door, cabinet, *rng.choice(list(KINDS), 6)]
        self.clutter, self.clutter_joints = [], []
        for i, kind in enumerate(order):
            r = KINDS[kind]
            for _ in range(300):
                a, dist = rng.uniform(-math.pi, math.pi), rng.uniform(1.2, 3.4)
                x, y = KEEP_OUT[0] + dist * math.cos(a), KEEP_OUT[1] + dist * math.sin(a)
                if dist > KEEP_OUT[2] + r and all(math.hypot(x - u, y - v) > 0.8 * (r + s) for u, v, s in self.clutter):
                    break
            else:
                continue
            face = a + math.pi + rng.uniform(-0.5, 0.5)
            root = new_body(f"clutter{i}_{kind.__name__}_root", pos=[x, y, 0], quat=[math.cos(face / 2), 0, 0, math.sin(face / 2)])
            self.clutter_joints += kind(root, f"clutter{i}", rng)
            self.model.worldbody.append(root)
            self.clutter.append((x, y, r))

    def _reset_internal(self):
        super()._reset_internal()
        for name, q in self.clutter_joints:
            self.sim.data.set_joint_qpos(name, q)

    def get_ep_meta(self):
        return {"lang": "Get up and walk clear of the furniture."}


def _robot(m, body):
    while body and not m.body(body).name.startswith(("robot0_", "gripper0_")):
        body = m.body_parentid[body]
    return bool(body)


def open_kitchen(w, seed=0, share=0.7):
    m, d, rng, opened = w.env.sim.model._model, w.env.sim.data._data, np.random.default_rng(seed), []
    for j in range(m.njnt):
        n = m.joint(j).name
        if m.jnt_type[j] not in (2, 3) or n.startswith(("robot0_", "gripper0_")) or not any(k in n.lower() for k in ("door", "drawer", "rack", "slide", "hinge")):
            continue
        lo, hi = m.jnt_range[j]
        far = hi if abs(hi) >= abs(lo) else lo
        if rng.random() < share and abs(far) > 0.1:
            d.qpos[m.jnt_qposadr[j]] = far * rng.uniform(0.4, 1.0)
            opened.append(n)
    mujoco.mj_forward(m, d)
    return opened


def drop(w, seed=0, speed=2.0, reach=0.9, tries=400):
    m, d, rng = w.env.sim.model._model, w.env.sim.data._data, np.random.default_rng(seed)
    bq, bv, qa, va = w.mmap["base_qpos_adr"], w.mmap["base_qvel_adr"], w.mmap["qpos_adr"], w.mmap["qvel_adr"]
    things = getattr(w.env, "clutter", None)
    home, keep = d.qpos[bq:bq + 2].copy(), d.qpos.copy()
    robot = np.array([_robot(m, b) for b in m.geom_bodyid])
    floor = np.array([m.geom(g).name.startswith("floor_room_") or m.body(m.geom_bodyid[g]).name == "floor_room_main" for g in range(m.ngeom)])
    zeros = np.zeros(world.N_MOTORS)
    for _ in range(tries):
        d.qpos[:], d.qvel[:] = keep, 0.0
        if things:
            x, y, r = things[rng.integers(len(things))]
            a, dist = rng.uniform(-math.pi, math.pi), r + rng.uniform(-0.2, reach)
            xy = np.array([x + dist * math.cos(a), y + dist * math.sin(a)])
        else:
            xy = home + rng.uniform(-1.2, 1.2, 2)
        q = Rotation.random(random_state=int(rng.integers(2**31))).as_quat()
        d.qpos[bq:bq + 3] = [*xy, rng.uniform(0.35, 0.8)]
        d.qpos[bq + 3:bq + 7] = q[[3, 0, 1, 2]]
        lo, hi = w.mmap["q_min"], w.mmap["q_max"]
        d.qpos[qa] = np.clip(w.q_init + rng.uniform(-0.35, 0.35, len(qa)) * (hi - lo), lo, hi)
        mujoco.mj_forward(m, d)
        c = d.contact
        g1, g2 = c.geom1[:d.ncon], c.geom2[:d.ncon]
        if np.any((robot[g1] | robot[g2]) & (c.dist[:d.ncon] < -0.001)):
            continue
        d.qvel[bv:bv + 2], d.qvel[bv + 3:bv + 6] = rng.uniform(-speed, speed, 2), rng.uniform(-3, 3, 3)
        w.ctrl.set_motor_cmd(q=d.qpos[qa].copy(), dq=zeros, kp=zeros, kd=zeros, tau=zeros)
        mujoco.mj_forward(m, d)
        w.ep_ticks = w._upright_streak_ticks = w._nan_streak = w._recovery_cooldown = 0
        w._was_fallen = True
        eyes_only(w)
        if w._renderer is not None:
            w._render_retina()
        return True
    d.qpos[:], d.qvel[:] = keep, 0.0
    mujoco.mj_forward(m, d)
    return False


BLIND = {"clearance_8": [3.0] * 8, "min_m": 3.0, "open_dir": [0.0, 0.0]}


def eyes_only(w):
    bq = w.mmap["base_qpos_adr"]
    w.origin = w.env.sim.data._data.qpos[bq:bq + 2].copy()
    if getattr(w, "own_eyes", False):
        return w
    w.own_eyes = True
    if w._renderer is not None:
        def render():
            w._renderer.update_scene(w.env.sim.data._data, camera=w.head_cam, scene_option=w._vopt)
            eye = w._renderer.render()
            w.retina.publish(np.concatenate([eye, np.zeros_like(eye), np.zeros_like(eye)], axis=1))
        w._render_retina = render
        render()
    return w


def make_room(seed=0, render=True):
    from sim_env import make_sim_world
    return eyes_only(make_sim_world(task=TASK, seed=seed, render=render))


def make_kitchen(layout=1, style=1, seed=0, render=True):
    from sim_env import make_sim_world
    w = make_sim_world(task="OpenDrawer", seed=42, layout_id=layout, style_id=style, render=render)
    w.opened = open_kitchen(w, seed)
    return eyes_only(w)


_step = world.RoboCasaG1World.step


def step_own_eyes(self):
    if self.tasks[self.task_idx] == TASK and not getattr(self, "own_eyes", False):
        eyes_only(self)
    state = _step(self)
    if getattr(self, "own_eyes", False):
        state["spatial"] = dict(BLIND)
        for k in ("pelvis_pos", "l_hand", "r_hand", "l_foot", "r_foot"):
            p = state["body"][k]
            state["body"][k] = [round(p[0] - float(self.origin[0]), 4), round(p[1] - float(self.origin[1]), 4), p[2]]
    return state


world.RoboCasaG1World.step = step_own_eyes
