"""python test_pocket.py"""
import inspect

import numpy as np

import body
from pocket import Pocket
from trial import scene, visit, write_note


def test_same_visit_same_result():
    assert visit(80000, 0, 1., 1., True) == visit(80000, 0, 1., 1., True)


def test_touch_changes_no_physics():
    """A body that ignores touch must live the same life with and without it."""
    ends = []
    for touch in (False, True):
        w = Pocket((.03, .08), 1., touch, seed=5)
        for i in range(150):
            w.step(np.array([0., -.03 + i * .001]), np.array([0., .1]), .04)
            w.obs()
        ends.append(np.concatenate([w.d.qpos, w.lag]))
    assert np.array_equal(*ends)


def test_clean_joints_feel_the_part_and_nothing_else():
    for part, felt in (((.05, .08), True), ((-.10, .08), False)):
        w, most = Pocket(part, 0., False), 0.
        cmd = np.array([0., -.03])
        for i in range(120):
            v = np.array([0., .1])
            w.step(cmd, v, 0.)
            cmd = cmd + v * .01
        for i in range(60):
            v = np.array([.1, 0.])
            w.step(cmd, v, 0.)
            cmd = cmd + v * .01
            most = max(most, -w.obs()["lag"][0]) if i > 5 else 0.
        assert (most > .12) == felt, most


def test_body_never_sees_the_answer():
    src = inspect.getsource(body)
    assert "part()" not in src and "qpos" not in src and "scene" not in src


def test_told_region_holds_the_part():
    for place in range(200):
        for h in (0., .5, 1.):
            part, u = scene(place, 0)
            assert (abs(u * h) <= h).all() and abs(part[0]) <= .12 and .03 <= part[1] <= .14


def test_note_needs_a_find():
    assert write_note([]) is None
    assert abs(write_note([(0., .1), (.02, .1)])[0] - .01) < 1e-9


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"):
            f()
            print("ok", name)
