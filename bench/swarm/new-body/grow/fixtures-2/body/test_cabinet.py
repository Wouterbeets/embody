"""The choices of cabinet.py without a simulator: which door, which hand, where to stand. PYTHONPATH=$BODY python -m pytest -q test_cabinet.py"""
import math

import numpy as np
import pytest

import cabinet
import works
from cabinet import Cabinet

LINE = np.zeros(2)                                    # where the robot was laid down


def handle(right, yaw, ahead=1.0, z=1.58):
    """A handle so far to the right of the line of a body that faces yaw."""
    return np.array((ahead * math.cos(yaw) + right * math.sin(yaw), ahead * math.sin(yaw) - right * math.cos(yaw), z))


def aim(right, yaw, past=(), seen=()):
    return Cabinet.aim({"back": 0.0}, handle(right, yaw), LINE, yaw, list(past), [handle(r, yaw) for r in seen])


YAWS = [0.0, math.pi / 2, math.pi, -math.pi / 2, 0.3]


@pytest.mark.parametrize("yaw", YAWS)
def test_one_door_is_hinged_away_from_its_handle(yaw):
    for right, side in ((0.2, "l"), (-0.2, "r")):
        w = aim(right, yaw)
        assert w["side"] == side and w["how"] == {"last": True, "again": False} and np.allclose(w["spot"], handle(right, yaw))


@pytest.mark.parametrize("yaw", YAWS)
def test_a_pair_starts_right_whichever_handle_was_seen(yaw):
    for right in (0.05, -0.05):
        w = aim(right, yaw)
        assert w["side"] == "r" and w["how"] == {"last": False, "again": False} and np.allclose(w["spot"], handle(0.05, yaw))


@pytest.mark.parametrize("yaw", YAWS)
def test_then_the_left_one_and_both_again_after_it_slipped(yaw):
    opened = {"why": "next door", "side": "r"}
    for right in (0.05, -0.05):
        w = aim(right, yaw, [opened])
        assert w["side"] == "l" and w["how"] == {"last": True, "again": False} and np.allclose(w["spot"], handle(-0.05, yaw))
        assert aim(right, yaw, [opened, {"why": "door not opened", "side": "l"}])["side"] == "l"
        assert aim(right, yaw, [opened, {"why": "slipped", "side": "l"}])["side"] == "r"


def test_a_door_tried_in_vain_is_first_taken_round_by_the_near_hand():
    for why, again in (("tipping", True), ("door not opened", True), ("fell", True), ("out of reach", False)):
        assert aim(0.2, 0.0, [{"why": why, "side": "l"}])["how"]["again"] is again, why
    opened, tipped = {"why": "next door", "side": "r"}, {"why": "tipping", "side": "r"}
    assert aim(0.05, 0.0, [tipped])["how"] == {"last": False, "again": True}
    assert aim(0.05, 0.0, [tipped, opened])["how"] == {"last": True, "again": False}
    assert aim(0.05, 0.0, [opened, {"why": "slipped", "side": "l"}])["how"] == {"last": False, "again": True}


@pytest.mark.parametrize("yaw", YAWS)
def test_two_handles_side_by_side_are_a_pair_also_off_the_line(yaw):
    """Kitchen 7: handles 0.05 and 0.14 m to the right of the line. Kitchen 20: both half a metre aside."""
    for a, b in ((0.052, 0.142), (0.142, 0.052), (-0.52, -0.58), (-0.52, -0.562)):
        w = aim(a, yaw, seen=(a, b, 1.05))
        assert w["side"] == "r" and w["how"] == {"last": False, "again": False} and np.allclose(w["spot"], handle(max(a, b), yaw))
        opened = {**w, "why": "next door"}
        for right in (a, b):                              # the open door's handle is gone, or not
            w = aim(right, yaw, [opened])
            assert w["side"] == "l" and w["how"] == {"last": True, "again": False} and np.allclose(w["spot"], handle(min(a, b), yaw), atol=2e-3)
    assert aim(0.2, yaw, seen=(0.2, 0.49, 0.225))["side"] == "l"      # neighbours, and a second mark of the same handle


@pytest.mark.parametrize("yaw", YAWS)
def test_the_stance_is_before_the_door_and_toward_its_hinge(yaw):
    for side, sign in (("r", 1), ("l", -1)):
        x, y, h = Cabinet.stance("open_cabinet", handle(0.0, yaw), yaw, side)
        back = np.array((x, y)) @ (math.cos(yaw), math.sin(yaw))
        right = np.array((x, y)) @ (math.sin(yaw), -math.cos(yaw))
        assert h == yaw and back == pytest.approx(1.0 - Cabinet.BEFORE) and sign * right == pytest.approx(Cabinet.SIDE - cabinet.SEAM)


def test_every_promise_is_a_fact_the_plan_can_tell():
    run = cabinet.OpenLeaves(works.Arms(), cabinet.Frame(1.0, 0.0, 0.0), [cabinet.Leaf(1, -cabinet.SEAM, cabinet.BAR, 1.39)])
    for name, p in cabinet.PHASES.items():
        run._in(name)
        assert all(run.known[k] is False for k in p["expect"]), name


def test_the_frame_knows_the_skill():
    assert works.SKILL["OpenCabinet"].cls is Cabinet
