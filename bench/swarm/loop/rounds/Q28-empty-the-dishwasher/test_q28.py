"""python -m pytest -q test_q28.py   (openings.pkl must exist: python openings.py)"""
import mujoco
import numpy as np

import practice
import stages
import teach
from washer import Washer, _model


def hand(stage):
    return [stages.HAND[stage][k[0]] for k in stages.KNOBS[stage]]


def test_only_friction_can_hold_a_plate():
    m = _model()[0]
    assert m.neq == 0 and not np.any(m.geom_margin) and not np.any(m.actuator_trntype == int(mujoco.mjtTrn.mjTRN_BODY))
    assert m.ntendon == 0 and not np.any(m.body_gravcomp)


def test_a_plate_with_no_friction_slips_out():
    seed = practice.FRESH[0]
    assert practice.play("lift", hand("lift"), seed)["held"]
    w, begin = practice.opening("lift", seed)
    plate = [g for g in range(w.m.ngeom) if w.m.geom_bodyid[g] in w.plates]
    fingers = [g for g in range(w.m.ngeom) if w.m.geom_bodyid[g] in w.fingers]
    w.m.geom_friction[plate + fingers] = 1e-3
    assert not stages.play(w, "lift", stages.HAND["lift"], begin)[0]["held"]


def test_an_opening_is_the_moment_it_was_taken_from():
    seed = practice.FRESH[0]
    whole = stages.chain(seed, stages.HAND)
    assert whole["lift"]["success"] and practice.play("lift", hand("lift"), seed)["success"]
    assert np.allclose(whole["lift"]["plate"], practice.play("lift", hand("lift"), seed)["plate"], atol=.01)


def test_both_hands_do_the_same():
    left, right = [next(s for s in practice.FRESH if Washer(s).side == k) for k in (0, 1)]
    for s in (left, right):
        assert practice.play("pull", hand("pull"), s)["success"]


def test_hand_and_start_lie_inside_the_ranges():
    for st in stages.ORDER:
        low, high, start, _ = stages.bounds(st)
        for v in (start, np.array(hand(st))):
            assert np.all(low <= v) and np.all(v <= high)
        assert set(stages.HAND[st]) == {k[0] for k in stages.KNOBS[st]}


def test_notes_are_filled_in():
    for st in stages.ORDER:
        for text in (teach.note(st, "a.json"), teach.note(st, "a.json", teach.TOLD[st]), teach.note(st, "a.json", "x", {"knee": 1})):
            assert "{T" not in text and "{P" not in text and "a.json" in text
        assert teach.TOLD[st] not in teach.note(st, "a.json")
