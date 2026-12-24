"""One house that stays as the robot leaves it: a RoboCasa kitchen with every fixture the kitchen body knows, plus a hoop and a ball.

RoboCasa loads a new kitchen for every task and lays the robot down in front of the right fixture. Here there is one kitchen for the
whole outing, so the robot has to walk from job to job and live with what it did before. Each job is judged by RoboCasa's own rule.
"""
import math

import numpy as np
import robocasa.utils.env_utils as EnvUtils
from robocasa.environments.kitchen.atomic.kitchen_pick_place import PickPlaceCounterToSink
from robocasa.models.fixtures import FixtureType
from robosuite.utils.mjcf_utils import array_to_string as s
import xml.etree.ElementTree as ET

BALL = dict(radius=.0335, mass=.058)                 # a tennis ball: what a Dex3 hand can close around
RING = dict(radius=.225, tube=.009, segments=24)     # regulation width, hung lower
JOBS = ("PickPlaceCounterToSink", "TurnOnSinkFaucet", "TurnOnMicrowave", "StartCoffeeMachine", "OpenCabinet", "OpenDrawer", "CloseDrawer",
        "OpenMicrowave")
HOOP = dict(pos=(0., 0.), yaw=0., height=1.5)         # set by whoever builds the house; yaw points from the board to the thrower


class House(PickPlaceCounterToSink):
    """All eight jobs at once. `judge(job)` is the success rule of the RoboCasa task of that name; `places[job]` where it would stand the robot."""

    hoop = None

    def _setup_kitchen_references(self):
        super()._setup_kitchen_references()
        ref = lambda n, t: self.register_fixture_ref(n, dict(id=t))
        self.coffee_machine = ref("coffee_machine", FixtureType.COFFEE_MACHINE)
        self.microwave = ref("microwave", FixtureType.MICROWAVE)
        self.cabinet = ref("cabinet", FixtureType.CABINET_WITH_DOOR)
        for _ in range(7):                                   # as ManipulateDrawer does: a drawer with room to stand beside
            self.drawer = self.get_fixture(id=FixtureType.TOP_DRAWER)
            self.beside = self._beside_drawer()
            if self.beside:
                break
        self.drawer = self.register_fixture_ref("drawer", dict(id=self.drawer))

    def _beside_drawer(self):
        """RoboCasa stands the robot beside the drawer, not in front of it (kitchen_drawer.py, _place_robot)."""
        from robocasa.environments.kitchen.atomic.kitchen_drawer import ManipulateDrawer
        x, out = self.drawer.width / 2 + .20, []
        for side in (-1, 1):
            at = lambda dx: EnvUtils.compute_robot_base_placement_pose(self, ref_fixture=self.drawer, offset=(side * dx, -.10))
            test, _ = at(x + .23)
            try:
                bad = self.check_fxtr_contact(test) or ManipulateDrawer._point_outside_scene(self, test)
            except AttributeError:
                bad = False
            if not bad:
                out.append(at(x))
        return out[int(self.rng.integers(len(out)))] if out else None

    def check_fxtr_contact(self, pos):
        from robocasa.environments.kitchen.atomic.kitchen_drawer import ManipulateDrawer
        return ManipulateDrawer.check_fxtr_contact(self, pos)

    def _get_obj_cfgs(self):
        cfgs = super()._get_obj_cfgs()
        cfgs.append(dict(name="meal", obj_groups="food", placement=dict(fixture=self.microwave, size=(.05, .05), ensure_object_boundary_in_range=False,
                                                                        try_to_place_in="container")))
        cfgs.append(dict(name="mug", obj_groups="mug", placement=dict(fixture=self.coffee_machine, ensure_object_boundary_in_range=False, margin=0.,
                                                                       ensure_valid_placement=False, rotation=(np.pi / 8, np.pi / 4))))
        return cfgs

    def _load_model(self, *a, **k):
        super()._load_model(*a, **k)
        if "ball" not in {b.get("name") for b in self.model.worldbody.iter("body")}:
            self._add_hoop()
        self.places = {}
        for job, fx in zip(JOBS, (self.sink, self.sink, self.microwave, self.coffee_machine, self.cabinet, None, None, self.microwave)):
            p, o = self.beside or (None, None) if fx is None else EnvUtils.compute_robot_base_placement_pose(self, ref_fixture=fx)
            self.places[job] = None if p is None else (float(p[0]), float(p[1]), float(o[2]))

    def _add_hoop(self):
        h = {**HOOP, **(self.hoop or {})}
        w = self.model.worldbody
        c, sn = math.cos(h["yaw"]), math.sin(h["yaw"])
        post = ET.SubElement(w, "body", name="hoop", pos=s([*h["pos"], 0]), quat=s([math.cos(h["yaw"] / 2), 0, 0, math.sin(h["yaw"] / 2)]))
        z, r, n = h["height"], RING["radius"], RING["segments"]
        g = lambda **k: ET.SubElement(post, "geom", **{a: s(v) if isinstance(v, (list, tuple)) else str(v) for a, v in k.items()})
        solid, seen = dict(group=0, contype=1, conaffinity=1, rgba=[0, 0, 0, 0]), dict(group=1, contype=0, conaffinity=0, mass=0)
        def both(col, **k):
            g(**k, **solid); g(**k, **seen, rgba=col)
        both([.93, .93, .95, 1], type="box", size=[.012, .32, .22], pos=[-.10 - r, 0, z + .17])
        g(type="box", size=[.002, .10, .075], pos=[-.087 - r, 0, z + .13], **seen, rgba=[.85, .2, .1, 1])
        both([.35, .36, .4, 1], type="cylinder", size=[.03, (z + .17) / 2], pos=[-.15 - r, 0, (z + .17) / 2])
        both([.35, .36, .4, 1], type="cylinder", size=[.22, .015], pos=[-.15 - r, 0, .016])
        both([.9, .35, .1, 1], type="box", size=[.05, .02, .008], pos=[-.045 - r, 0, z])
        P = [(r * math.cos(2 * math.pi * k / n), r * math.sin(2 * math.pi * k / n)) for k in range(n + 1)]
        for a, b in zip(P, P[1:]):
            both([.9, .35, .1, 1], type="capsule", size=[RING["tube"]], fromto=[*a, z, *b, z])
        for k in range(0, n, 2):                             # a net to look at; it does not touch the ball
            a = 2 * math.pi * k / n
            g(type="capsule", size=[.0025], fromto=[r * math.cos(a), r * math.sin(a), z, .55 * r * math.cos(a + .5), .55 * r * math.sin(a + .5), z - .3], **seen, rgba=[1, 1, 1, .9])
            g(type="capsule", size=[.0025], fromto=[r * math.cos(a), r * math.sin(a), z, .55 * r * math.cos(a - .5), .55 * r * math.sin(a - .5), z - .3], **seen, rgba=[1, 1, 1, .9])
        ball = ET.SubElement(w, "body", name="ball", pos=s([*h["pos"], .05]))
        ET.SubElement(ball, "freejoint", name="ball")
        ET.SubElement(ball, "geom", name="ball", type="sphere", size=str(BALL["radius"]), mass=str(BALL["mass"]), friction="0.9 0.005 0.0001", condim="4",
                      priority="1", solref="0.004 1", group="0", contype="1", conaffinity="1", rgba="0 0 0 0")
        ET.SubElement(ball, "geom", type="sphere", size=str(BALL["radius"]), mass="0", group="1", contype="0", conaffinity="0", rgba=".8 .95 .15 1")
        self.hoop_at = dict(h, centre=[*h["pos"], z])

    def _setup_scene(self):
        super()._setup_scene()
        self.sink.set_handle_state(mode="off", env=self, rng=self.rng)
        for f in (self.drawer, self.cabinet, self.microwave):
            f.close_door(env=self)

    def judge(self, job):
        """RoboCasa's own `_check_success` of the task with this name."""
        if job == "PickPlaceCounterToSink":
            return bool(super()._check_success())
        if job == "TurnOnSinkFaucet":
            return bool(self.sink.get_handle_state(env=self)["water_on"])
        if job == "TurnOnMicrowave":
            return bool(self.microwave.get_state()["turned_on"] and self.microwave.gripper_button_far(self, button="start_button"))
        if job == "StartCoffeeMachine":
            return bool(self.coffee_machine.get_state()["turned_on"] and self.coffee_machine.gripper_button_far(self))
        if job == "OpenDrawer":
            return all(p >= .95 for p in self.drawer.get_door_state(env=self).values())
        if job == "CloseDrawer":
            return all(p <= .05 for p in self.drawer.get_door_state(env=self).values())
        if job in ("OpenCabinet", "OpenMicrowave"):
            return bool((self.cabinet if job == "OpenCabinet" else self.microwave).is_open(env=self))
        raise KeyError(job)

    def _check_success(self):
        return False
