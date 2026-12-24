"""One handle, seen by a robot that turns: its directions must stay put in the room, and come out in the pelvis frame of the last picture.

  python test_turn.py [eye.npz]
"""
import math
import sys
from pathlib import Path

import numpy as np

import eye as E


def sighting(room, normal, long, Rp, pp, kind="drawer_handle"):
    return E.Thing(kind=kind, pos=Rp.T @ (room - pp), room=room, doubt=0.01, normal=Rp.T @ normal, long=Rp.T @ long, half=0.1, votes=0.9, score=0.9, last=0, views=1, cam="head", cov=1e-4 * np.eye(3))


def test(weights=None):
    room, normal, long = np.array([1.0, 0.2, 0.1]), np.array([-1.0, 0.0, 0.0]), np.array([0.0, 1.0, 0.0])
    for turns in ((0, 40), (0, 90, 180), (170, -170), (20, 20, 20)):
        eye = E.Eye(weights, threaded=False)
        for i, deg in enumerate(turns):
            a = math.radians(deg)
            Rp, pp = E.quat_mat(np.array([math.cos(a / 2), 0, 0, math.sin(a / 2)])), np.array([0.1 * i, 0.0, 0.0])
            s = sighting(room, normal, long * (-1) ** i, Rp, pp)
            eye._gather([s], "head", 50 * i, Rp @ eye_cam(eye), pp, Rp, pp, "head", np.ones((60, 80)), np.zeros((60, 80)), np.full((40, 3), 9.0))
        t, = eye.things
        assert np.allclose(t.front, normal, atol=1e-6), (turns, "front", t.front)
        assert np.allclose(t.normal, Rp.T @ normal, atol=1e-6), (turns, "normal", t.normal)
        assert abs(t.long @ (Rp.T @ long)) > 0.999, (turns, "long", t.long)
        assert np.allclose(t.pos, Rp.T @ (room - pp), atol=1e-6) and np.allclose(t.room, room, atol=1e-6), (turns, "place")
        print("turned", turns, "ok")


def eye_cam(eye):
    return eye.body.links(np.zeros(43))[0][eye.body.torso] @ E.HEAD_R


if __name__ == "__main__":
    test(sys.argv[1] if len(sys.argv) > 1 else None)
