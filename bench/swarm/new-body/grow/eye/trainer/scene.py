"""A RoboCasa kitchen as a place to take labelled pictures: builds it, knows where every part of interest is, poses the robot.

Simulator truth lives here and in render.py only; eye.py never imports either.
"""
import os
import sys
from pathlib import Path

os.environ.setdefault("MUJOCO_GL", "egl")
os.environ.setdefault("LP_NUM_THREADS", "1")
import yaml
yaml.safe_load = lambda f: yaml.load(f, Loader=yaml.CSafeLoader)          # same result, halves scene loading
KIT = Path(os.environ.get("KITCHEN_KIT", "/root/w/kit/kitchen")) / "embody/bench"
sys.path[:0] = [str(KIT / "robocasa"), str(KIT / "kitchen60/harness/fresh60/kit")]
import mujoco
import numpy as np
import robosuite
import world
from robocasa.environments.kitchen.atomic.kitchen_pick_place import PickPlaceCounterToSink
from robocasa.models.fixtures import FixtureType

CLASSES = ("drawer_handle", "door_handle", "appliance_handle", "mw_handle", "mw_start", "mw_stop", "coffee_button",
           "lever", "spout", "sink", "sink_corner", "object", "door")
C = {n: i for i, n in enumerate(CLASSES)}
HELD_OUT = {6, 12, 18, 24, 30, 36, 42, 48, 54, 60}                       # the final comparison's kitchens: never loaded
EXAM = {15, 17, 21, 23, 27, 29, 33, 35, 39, 41, 45, 47, 51, 53, 57, 59}  # the loop's exam kitchens, set on 24 Dec at 21:00 UTC: not loaded since
TEST = [5, 11]                                                           # ours: neither layout nor style was ever trained on
ROOMS = [(5, 5), (11, 11), (5, 11), (11, 5)]                             # the kitchens of the bench: (layout, style)
DEV = (9,)                                                                # kept aside for choosing between settings
TRAIN = [k for k in range(1, 61) if k not in HELD_OUT | EXAM and k not in TEST]      # with DEV, which the trainer keeps apart
BAR = 0.006                                                              # a handle's point lies this far behind the front of its bar


class EyeScene(PickPlaceCounterToSink):
    """The counter-to-sink kitchen with more loose things about."""
    extra = 5

    def _get_obj_cfgs(self):
        cfgs = super()._get_obj_cfgs()
        for i in range(self.extra):
            ref = self.sink if i < 2 else self.get_fixture(FixtureType.COFFEE_MACHINE)
            cfgs.append(dict(name=f"more_{i}", obj_groups="all", placement=dict(
                fixture=self.get_fixture(FixtureType.COUNTER, ref=ref), sample_region_kwargs=dict(ref=ref),
                size=(1.2, 0.55), pos=(None, -1.0), offset=(0.0, 0.05))))
        return cfgs


class Scene:
    def __init__(self, layout, style, seed, task="EyeScene", allow=TRAIN):
        assert not {layout, style} & (HELD_OUT | EXAM) and layout in allow and style in allow, (layout, style)
        err = None
        for k in range(4):
            try:
                if task == "EyeScene":
                    EyeScene.extra = 5 - 2 * k if k < 3 else 0
                self.env = robosuite.make(task, robots=["SonicG1"], controller_configs=world.G1_PD_CFG, has_renderer=False,
                    has_offscreen_renderer=False, use_camera_obs=False, ignore_done=True, control_freq=50, layout_ids=layout, style_ids=style,
                    seed=seed + k, generative_textures=None, obj_registries=("objaverse", "lightwheel"))
                self.env.reset()
                break
            except Exception as e:
                err = e
        else:
            raise RuntimeError(f"kitchen {layout}/{style}: {err}")
        self.m, self.d = self.env.sim.model._model, self.env.sim.data._data
        mm = self.env.robots[0].composite_controller.mmap
        self.base, self.qa, self.lo, self.hi = mm["base_qpos_adr"], mm["qpos_adr"], mm["q_min"], mm["q_max"]
        m = self.m
        self.bname = [m.body(b).name for b in range(m.nbody)]
        self.gname = [m.geom(g).name for g in range(m.ngeom)]
        self.robot = np.array([self.bname[b].startswith(("robot0_", "gripper0_")) for b in m.geom_bodyid])
        self.cam = m.camera("robot0_head_camera").id
        self.torso, self.wrist = self.bname.index("robot0_torso_link"), [self.bname.index(n) for n in self.bname if n.endswith(("left_wrist_yaw_link", "right_wrist_yaw_link"))]
        self.qpos0 = self.d.qpos.copy()
        self.moving = [(m.joint(j).name, int(m.jnt_type[j]), int(m.jnt_qposadr[j]), *m.jnt_range[j]) for j in range(m.njnt)
                       if not m.joint(j).name.startswith(("robot0_", "gripper0_")) and m.jnt_type[j] in (2, 3)]
        self._parts()

    # ------------------------------------------------------------ what is where
    def _parts(self):
        """rows: class, body the point rides on, place, normal, long half axis (all in that body), half height, name."""
        m, d = self.m, self.d
        self.pose()
        rows, G, B = [], {n: i for i, n in enumerate(self.gname) if n}, self.bname

        def add(cls, b, p, n, long, half, name, target=False):
            R, o = d.xmat[b].reshape(3, 3), d.xpos[b]
            rows.append((C[cls], b, R.T @ (p - o), R.T @ n, R.T @ long, half, name))

        def box(g):
            return d.geom_xpos[g].copy(), d.geom_xmat[g].reshape(3, 3).copy(), m.geom_size[g].copy()

        def slab(g):
            """half sizes of a geom as a box, along its own axes"""
            s, t = m.geom_size[g], m.geom_type[g]
            return np.array([s[0], s[0], s[1] + (s[0] if t == 3 else 0)]) if t in (3, 5) else s.copy()

        def front(b):
            return -d.xmat[b].reshape(3, 3)[:, 1]                          # RoboCasa fixtures look along their own -y

        def joint(b):
            while b:
                if m.body_jntnum[b]:
                    return int(m.jnt_type[m.body_jntadr[b]])
                b = m.body_parentid[b]
            return -1

        def bar(cls, g, b, name, behind=0.0):
            p, R, s = d.geom_xpos[g].copy(), d.geom_xmat[g].reshape(3, 3), slab(g)
            n = front(b)
            deep = np.abs(R.T @ n) @ s
            k = int(np.argmax(s))
            add(cls, b, p + n * max(0.0, deep - BAR) * (behind > 0), n, R[:, k] * s[k], 0.0, name)

        doors = {}
        for n, g in G.items():
            b = int(m.geom_bodyid[g])
            if self.robot[g]:
                continue
            if n.endswith("_door_handle_reg_main") or (n.endswith("_door_handle_handle")):
                bar("drawer_handle" if joint(b) == 2 else "door_handle", g, b, B[b], 1.0)
                doors[int(m.body_parentid[b])] = d.geom_xpos[g]
            elif n.endswith("_door_handle_main"):
                bar("mw_handle" if n.startswith("microwave") else "appliance_handle", g, b, n)
                if n.startswith("microwave"):
                    doors[b] = d.geom_xpos[g]
            elif n.startswith("microwave") and n.endswith(("_start_button", "_stop_button")) or n.startswith("coffee") and "_start_button" in n:
                p, R, s = box(g)
                s = slab(g)
                k = int(np.argmin(s))
                a, f = R[:, k], front(b)
                a = a * np.sign(a @ (f + np.array([0, 0, 0.5])))
                cls = "coffee_button" if n.startswith("coffee") else "mw_start" if n.endswith("start_button") else "mw_stop"
                j = int(np.argmax(np.where(np.arange(3) == k, -1, s)))
                add(cls, b, p + a * s[k], a, R[:, j] * s[j], 0.0, n)
            elif n.startswith("sink") and B[b].endswith("_handle"):
                if n.endswith("_handle_main"):
                    root = int(m.body_parentid[b])
                    p, R, s = d.geom_xpos[g].copy(), d.geom_xmat[g].reshape(3, 3), slab(g)
                    k = int(np.argmax(s))
                    add("lever", b, p, front(root), R[:, k] * s[k], 0.0, n)
            elif n.startswith("sink") and n.endswith("_reg_main"):
                p, R, s = box(g)
                top = p[2] + s[2]
                bas = [box(G[k]) for k in G if k.startswith(n[:-9]) and "_reg_basin" in k]
                if bas:
                    q = np.concatenate([[(R.T @ (o - p)) - h, (R.T @ (o - p)) + h] for o, _, h in bas])
                    lo, hi = q.min(0), q.max(0)
                    mid = p + R @ ((lo + hi) / 2)
                    mid[2] = top
                    f = front(b)
                    add("sink", b, mid, f, R[:, 0] * (hi[0] - lo[0]) / 2, (hi[1] - lo[1]) / 2, n)
                    for x in (lo[0], hi[0]):
                        for y in (lo[1], hi[1]):
                            c = p + R @ np.array([x, y, 0])
                            c[2] = top
                            add("sink_corner", b, c, f, np.zeros(3), 0.0, n)
        for s in range(m.nsite):
            n = m.site(s).name
            if n.startswith("sink") and n.endswith("water"):
                b = int(m.site_bodyid[s])
                p = d.site_xpos[s] + d.site_xmat[s].reshape(3, 3)[:, 2] * m.site_size[s][1]
                add("spout", b, p, front(int(m.body_parentid[b])), np.zeros(3), 0.0, n)
        for b, handle in doors.items():                                    # the panel itself: the box round what is drawn of it
            if joint(b) != 3:
                continue
            R, o = d.xmat[b].reshape(3, 3), d.xpos[b]
            lo, hi = np.full(3, 9.0), np.full(3, -9.0)
            for g in range(m.body_geomadr[b], m.body_geomadr[b] + m.body_geomnum[b]):
                if m.geom_group[g] == 1 and m.geom_rgba[g][3] > 0:
                    a, h = m.geom_aabb[g][:3], m.geom_aabb[g][3:]
                    Q = R.T @ d.geom_xmat[g].reshape(3, 3)
                    c, h = R.T @ (d.geom_xpos[g] - o) + Q @ a, np.abs(Q) @ h
                    lo, hi = np.minimum(lo, c - h), np.maximum(hi, c + h)
            if hi[0] > lo[0]:
                n = front(b)
                c = o + R @ np.array([(lo[0] + hi[0]) / 2, lo[1], (lo[2] + hi[2]) / 2])
                add("door", b, c, n, R[:, 0] * (hi[0] - lo[0]) / 2, (hi[2] - lo[2]) / 2, B[b])
        self.things = []
        for n, g in G.items():
            if n.endswith("_reg_bbox") and n.startswith(("obj", "distr", "more")):
                p, R, s = box(g)
                b = int(m.geom_bodyid[g])
                up = int(np.argmax(np.abs(R[2])))
                side = [k for k in range(3) if k != up]
                k = max(side, key=lambda k: s[k])
                add("object", b, p, np.array([0, 0, 1.0]), R[:, k] * s[k], s[up], n)
                self.things.append((len(rows) - 1, b, s))
        self.cls = np.array([r[0] for r in rows])
        self.body = np.array([r[1] for r in rows])
        self.p, self.n, self.l = (np.stack([r[k] for r in rows]) for k in (2, 3, 4))
        self.half, self.names = np.array([r[5] for r in rows]), [r[6] for r in rows]

    def where(self):
        """-> places, normals, long half axes of every part in the world as it stands now."""
        R, o = self.d.xmat[self.body].reshape(-1, 3, 3), self.d.xpos[self.body]
        turn = lambda v: np.einsum("nij,nj->ni", R, v)
        return o + turn(self.p), turn(self.n), turn(self.l)

    # ------------------------------------------------------------ posing
    def pose(self):
        mujoco.mj_kinematics(self.m, self.d)
        mujoco.mj_comPos(self.m, self.d)
        mujoco.mj_camlight(self.m, self.d)

    def set_robot(self, q, pos, quat):
        self.d.qpos[self.base:self.base + 3], self.d.qpos[self.base + 3:self.base + 7], self.d.qpos[self.qa] = pos, quat, q
        self.pose()

    def shuffle(self, rng, still=False):
        """Doors, drawers, levers and loose things in a new state."""
        self.d.qpos[:] = self.qpos0
        if still:
            return self.pose()
        for name, kind, adr, lo, hi in self.moving:
            low = name.lower()
            if hi <= lo:
                continue
            if "sink" in low or "knob" in low:
                self.d.qpos[adr] = rng.uniform(lo, hi) * (rng.random() < 0.7)
            elif ("door" in low or "slide" in low or "micro" in low) and rng.random() < 0.2:
                self.d.qpos[adr] = rng.uniform(lo, hi)
        for _, b, _ in self.things:
            j = self.m.body_jntadr[b]
            a = self.m.jnt_qposadr[j]
            t = rng.uniform(-np.pi, np.pi)
            q = np.zeros(4)
            mujoco.mju_mulQuat(q, np.array([np.cos(t / 2), 0, 0, np.sin(t / 2)]), self.d.qpos[a + 3:a + 7].copy())
            self.d.qpos[a + 3:a + 7] = q
        self.pose()

    def close(self):
        self.env.close()
