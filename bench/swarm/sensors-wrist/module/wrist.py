"""Aim the hand with the wrist cameras: while it comes down behind an object, see where that object really stands, and correct.

A rung like any other; the whole hook into the body is one line at the end of RUNGS in motor.py:
    ("wrist", "wrist", "WristAim"),
Without `senses.wrist_l` / `wrist_r` in the state (or without libwrist_eye.so) it does nothing and the body behaves as before.

The head camera names the object and brings the body there. From the moment the hand is out over the worktop its own camera looks at the
same place from 30 cm, so the depth picture alone settles three things the head can only guess (wrist_eye.c does the pixels):
  place   the middle of the thing that stands nearest to where the hand was sent -> the servo's frame moves there
  width   -> the hand comes down clear of its side, not on its shoulder
  worktop its height -> a hand stopped above it stands on the thing and must hop
Before that it looks at its own hand, whose shape is known (wrist_hand.bin): from how the hand lies in the picture follows how the camera sits
in its bracket, so a camera mounted a little crooked does no harm. That is measured once per hand and kept.

The end of the stroke belongs to the sink, not to the object, so it stays where it was planned.

Works for the sweeps of skills.json and for the grasps of sensors-hands/grasp.py (skills with a "grasp" key), which only need the place.
"""
from __future__ import annotations

import ctypes
import math
from collections import deque
from pathlib import Path

from robot_core import DT, Frame, clamp, mat_mul, mat_vec

TASK = "PickPlaceCounterToSink"
MOUNT, AIM = (0.02, -0.02, 0.075), (0.165, -0.03, 0.0)      # camera and the point it looks at, left wrist_yaw link; y flips on the right
FOVY, ROWS = math.radians(58.0), 120                         # RealSense D405; the focal length in pixels scales with the picture
OWN = (-0.10, -0.12, -0.09, 0.24, 0.10, 0.09)                # box in the left wrist link that holds the hand itself
TUCKED = (0.0, 0.9, 1.2, -0.15, -0.25, -0.15, -0.25)         # fingers on the way to the place, left hand; wrist_hand.bin shows them like this
HAND_FAR = 0.22         # m from the camera the hand ends
GATES = (0.02, 0.012, 0.008, 0.005, 0.004, 0.003, 0.003, 0.003)      # m, one per picture: how far a point may lie from the hand as drawn and still count
STARTS = ((0.0, 0.0), (0.012, 0.0), (-0.012, 0.0), (0.0, 0.012), (0.0, -0.012))    # m right, up: tried in turn until the hands lie on each other
SHARE, ROUGH = 0.4, 0.00075      # they do when this share of the hand fits, this well (m); a false fit has 0.25 and 0.0009
ASKEW = math.radians(7.0), 0.035         # more than this is not a crooked bracket but a wrong answer
PICTURES = 6            # pictures with the thing in them before the hand believes them
NEAR = 0.24             # m from where the hand was sent: further off it is another thing
WIDE, HIGH = 0.13, 0.32  # half size and height (m) of the largest thing a hand sweeps; the wall and the tap are larger or run off the map
MOST = 0.20             # m the hand may be moved, each way
FLAT = 0.05             # m: a higher thing shows its whole top beside the hand
HIDE = 0.02             # m the middle of a half-hidden thing may lie from the middle of what was seen
SLEW = 0.35             # m/s
CLEAR = 0.055           # m from the side of the thing to the middle of the hand coming down: half a hand with its thumb
TIP_UP = 0.018          # m above the worktop at which the fingertip frame stands when the hand rests on it
BAR = 0.035             # m higher than that: it stands on the thing
CARRY = 0.30            # m/s with the thing in the hand, as in grasp.py
SPEED = 0.22            # m/s along the worktop, as in pickplace.py


def camera_pose(side):
    """(R, p) of the camera in its wrist_yaw link, camera axes x right, y up, looking along -z."""
    s = 1.0 if side == "l" else -1.0
    p, a = ((v[0], v[1] * s, v[2]) for v in (MOUNT, AIM))
    z = [i - j for i, j in zip(p, a)]
    n = math.hypot(*z)
    z = [c / n for c in z]
    n = math.hypot(z[0], z[1])
    x = (-z[1] / n, z[0] / n, 0.0)                          # up x z
    y = (z[1] * x[2] - z[2] * x[1], z[2] * x[0] - z[0] * x[2], z[0] * x[1] - z[1] * x[0])
    return tuple(zip(x, y, z)), p


CAMERA = {s: camera_pose(s) for s in "lr"}


class Eye:
    """ctypes handle on wrist_eye.c for one camera's file."""

    def __init__(self, path):
        L = self.L = ctypes.CDLL(str(Path(__file__).with_name("libwrist_eye.so")))
        ptr = ctypes.c_void_p
        for name, res, args in (("open", ptr, [ctypes.c_char_p]), ("close", None, [ptr]), ("clear", None, [ptr]), ("table", ctypes.c_float, [ptr]),
                                ("add", ctypes.c_int, [ptr, ctypes.c_int64, ptr, ptr, ptr, ctypes.c_float]), ("things", ctypes.c_int, [ptr, ptr, ctypes.c_int]), ("hidden", ctypes.c_int, [ptr, ctypes.c_int]),
                                ("fit", ctypes.c_int, [ptr, ctypes.c_int64, ctypes.c_char_p, ctypes.c_float, ctypes.c_float, ctypes.c_float, ctypes.c_int, ptr]),
                                ("unfit", None, [ptr, ctypes.c_float, ctypes.c_float])):
            f = getattr(L, "wrist_" + name)
            f.restype, f.argtypes = res, args
        self.h = L.wrist_open(path.encode())
        if not self.h:
            raise OSError(f"no camera file {path}")
        self.out = (ctypes.c_float * 64)()

    def clear(self):
        self.L.wrist_clear(self.h)

    def add(self, tick, cam, hand, own, focal):
        box = lambda v: (ctypes.c_float * len(v))(*v)
        return self.L.wrist_add(self.h, tick, box(cam), box(hand), box(own), focal)

    def things(self):
        """-> worktop height or 0, [(x, y, half width, half depth, height, whole, hidden sides)] in map axes"""
        n, o = self.L.wrist_things(self.h, self.out, 8), self.out
        rows = [o[8 * i:8 * i + 8] for i in range(n)]
        return self.L.wrist_table(self.h), [((r[0] + r[1]) / 2, (r[2] + r[3]) / 2, (r[1] - r[0]) / 2, (r[3] - r[2]) / 2, r[6], r[7] > 0, self.L.wrist_hidden(self.h, i)) for i, r in enumerate(rows)]

    def fit(self, tick, as_drawn, focal, gate):
        """-> (R, p) camera as it sits -> camera as drawn, rms m, share of the hand that fits; None: no such picture"""
        o = self.out
        if self.L.wrist_fit(self.h, tick, as_drawn, focal, HAND_FAR, gate, 3, o) < 0:
            return None
        return (tuple(tuple(o[4 * i:4 * i + 3]) for i in range(3)), (o[3], o[7], o[11])), o[12], o[13]

    def unfit(self, x, y):
        self.L.wrist_unfit(self.h, x, y)

    def close(self):
        self.L.wrist_close(self.h)
        self.h = None


class WristAim:
    def __init__(self, ctx):
        self.ctx, self.eyes, self.events = ctx, {}, []
        self.camera, self.sat = dict(CAMERA), {}     # where each camera sits, and for which hands that was measured (or given up)
        self.fits = {"l": [0, 0], "r": [0, 0]}      # which start, which picture of it
        try:
            raw = Path(__file__).with_name("wrist_hand.bin").read_bytes()
            self.drawn = {"l": raw[:len(raw) // 2], "r": raw[len(raw) // 2:]}
        except OSError:
            self.drawn = {}
        self.error = ""                     # why the cameras are not used, once something was wrong with them
        self.reset()

    def reset(self, reason="episode"):
        self.log = None                     # the servo's log of the attempt being watched: a new attempt has a new one
        self.poses = deque(maxlen=64)       # (tick, Kin) of the last ticks: a picture belongs to the pose it was taken in
        self.believes = None                # (x, y) in the world of the thing under the hand, for whoever else wants it

    def pop_events(self):
        out, self.events = self.events, []
        return out

    def wants(self, side):
        """Would a picture of this hand be used now? For a rig that can save itself the trouble."""
        t = self.ctx.task
        return bool(t and self._mine(t) and t.servo.side == side and self._stage(t.servo) in ("over", "down"))

    # ------------------------------------------------------------ what the task is doing
    @staticmethod
    def _down(skill):
        """Index of the step that takes the hand down to the worktop: a probe, or a grasp's stroke that ends on touch. None: there is none."""
        return next((i for i, s in enumerate(skill["steps"]) if "probe" in s or "feel" in s), None)

    def _mine(self, task):
        return task.acting and task.name == TASK and self._down(task.skill) is not None and "dip" not in task.skill

    def _stage(self, servo):
        """over: on the way to the place, the hand may still be moved; down: it feels for the worktop; done: it pushes."""
        k = self._down(servo.skill)
        return "park" if servo.i < 1 else "over" if servo.i < k else "down" if servo.i == k else "done"

    # ------------------------------------------------------------ tick
    def observe(self, state):
        task, senses = self.ctx.task, state.get("senses")
        if not senses or self.error or task is None or not self._mine(task):
            self.log = self.believes = None
            return
        servo = task.servo
        note = senses.get("wrist_" + servo.side)
        if not note or not note.get("path"):
            return
        if servo.log is not self.log:
            self._begin(servo, note["path"])
            if self.error:
                return
        tick = state["tick"]
        self.poses.append((tick, self.ctx.senses.kin))
        stage = self._stage(servo)
        if stage == "over":
            if note["seq"] != self.seq:
                self.seq = note["seq"]
                if not self._sit(note["tick"], servo.side, state["motors"]["q"]):
                    self._look(note["tick"], servo.side)
            self._move(servo)
        elif stage == "down" and not self.settled:
            self._settle(servo)

    def _begin(self, servo, path):
        side = servo.side
        try:
            if side not in self.eyes:
                self.eyes[side] = Eye(path)
        except (OSError, AttributeError) as err:
            self.error = str(err)
            self.events.append({"name": "wrist.absent", "payload": {"why": self.error}})
            return
        self.eye = self.eyes[side]
        self.eye.clear()
        self.poses.clear()
        self.log, self.at = servo.log, servo.frame      # the map keeps the frame the hand was sent to
        self.seq, self.pictures, self.seen, self.thing, self.table = 0, 0, 0, None, 0.0
        self.shift, self.goal, self.settled = [0.0, 0.0], [0.0, 0.0], False

    def _sit(self, taken, side, q):
        """Use this picture to find how the camera sits. False: that is known, or cannot be told now; the picture is free for the worktop."""
        if side in self.sat or side not in self.drawn:
            return False
        s, first = (1.0, 29) if side == "l" else (-1.0, 36)
        if any(abs(s * q[first + i] - v) > 0.08 for i, v in enumerate(TUCKED)):
            return False                    # the fingers are not as in the drawing
        n = self.fits[side]
        got = self.eye.fit(taken, self.drawn[side], ROWS / 2 / math.tan(FOVY / 2), GATES[n[1]])
        if got is None:
            return True
        n[1] += 1
        if n[1] < len(GATES):
            return True
        (R, p), rough, share = got
        turn = math.acos(clamp((R[0][0] + R[1][1] + R[2][2] - 1) / 2, -1.0, 1.0))
        good = share > SHARE and rough < ROUGH and turn < ASKEW[0] and math.hypot(*p) < ASKEW[1]
        n[0], n[1] = n[0] + 1, 0
        if good:
            Rc, pc = CAMERA[side]
            d = mat_vec(Rc, p)
            self.camera[side] = mat_mul(Rc, R), (pc[0] + d[0], pc[1] + d[1], pc[2] + d[2])
        elif n[0] < len(STARTS):
            self.eye.unfit(*STARTS[n[0]])
            return True
        self.sat[side] = good
        self.events.append({"name": "wrist.sits", "payload": {"side": side, "measured": good, "deg": round(math.degrees(turn), 2),
                                                              "mm": round(1000 * math.hypot(*p), 1), "fits": round(share, 2), "rough_mm": round(1000 * rough, 2)}})
        return True

    def _look(self, taken, side):
        kin = next((k for t, k in self.poses if t == taken), None)
        if kin is None:
            return
        R, p = kin.link("l_wrist_yaw" if side == "l" else "r_wrist_yaw")
        Rc, pc = self.camera[side]
        f = self.at
        c, s = math.cos(f.yaw), math.sin(f.yaw)
        T = ((c, s, 0.0), (-s, c, 0.0), (0.0, 0.0, 1.0))
        flat = lambda R, p: [v for row, o in zip(mat_mul(T, R), mat_vec(T, (p[0] - f.x, p[1] - f.y, p[2]))) for v in (*row, o)]
        d = mat_vec(R, pc)
        own = OWN if side == "l" else (OWN[0], -OWN[4], OWN[2], OWN[3], -OWN[1], OWN[5])
        if self.eye.add(taken, flat(mat_mul(R, Rc), (p[0] + d[0], p[1] + d[1], p[2] + d[2])), flat(R, p), own, ROWS / 2 / math.tan(FOVY / 2)) < 0:
            return
        self.pictures += 1
        self.table, things = self.eye.things()
        fit = [t for t in things if t[5] and t[2] < WIDE and t[3] < WIDE and t[4] < HIGH and math.hypot(t[0], t[1]) < NEAR]
        if not fit:
            return
        self.thing = min(fit, key=lambda t: math.hypot(t[0], t[1]))
        self.seen += 1

    def _move(self, servo):
        """Slide the servo's frame under the hand to where the thing is, and outward until the hand clears its side."""
        if self.seen < PICTURES:
            return
        x, y, half, _, high, _, hidden = self.thing
        if servo.skill.get("grasp") == "top" and high < FLAT:       # the hand hides the near end of a flat thing: its middle then lies further that way
            x, y = self._behind(x, hidden & 1, hidden & 2), self._behind(y, hidden & 4, 0)      # beyond it lies only its own shadow
        s = 1.0 if servo.side == "r" else -1.0
        drop = next(q["to"][0] for q in reversed(servo.skill["steps"][:self._down(servo.skill)]) if "to" in q)     # how far beside the middle it comes down
        out = 0.0 if "grasp" in servo.skill else max(0.0, half + CLEAR - abs(drop))
        self.goal = [clamp(x + s * out, -MOST, MOST), clamp(y, -MOST, MOST)]
        self.believes = self.at.out((x, y, 0.0))[:2]
        gap = [g - v for g, v in zip(self.goal, self.shift)]
        far = math.hypot(*gap)
        k = min(1.0, SLEW * DT / far) if far > 1e-6 else 0.0
        self.shift = [v + k * g for v, g in zip(self.shift, gap)]
        dx, dy = self.at.turn_out(*self.shift)
        servo.frame = Frame(self.at.x + dx, self.at.y + dy, self.at.z, self.at.yaw)

    @staticmethod
    def _behind(v, low, high):
        """The middle of a thing of which one end was not seen: toward where the head camera put it (0), but not by more than HIDE."""
        if low and not high and v > 0:
            return max(0.0, v - HIDE)
        if high and not low and v < 0:
            return min(0.0, v + HIDE)
        return v

    def _settle(self, servo):
        """The hand goes down: size the rest of the skill for where it now stands."""
        self.settled = True
        note = {"pictures": self.pictures, "seen": self.seen, "table": round(self.table, 4), "shift": [round(v, 4) for v in self.shift],
                "thing": self.thing and [round(v, 3) for v in self.thing[:5]]}
        self.events.append({"name": "wrist.aim", "payload": note})
        k, steps, grasp = self._down(servo.skill), list(servo.skill["steps"]), "grasp" in servo.skill
        if self.table and "probe" in steps[k]:
            up = steps[k]["at"][2] if grasp else TIP_UP         # a grasp says itself how high its hand rests on the worktop
            steps[k] = servo.seg = dict(steps[k], at=[0.0, 0.0, self.table + up - self.at.z], **({} if grasp else {"bar": BAR}))
        j = next((i for i in range(k + 1, len(steps)) if "by" in steps[i] and "carry" in steps[i] and abs(steps[i]["by"][0]) > 0.02), None) if grasp else k + 1
        if self.seen >= PICTURES and j is not None and "by" in steps[j]:       # the stroke to the sink
            bx, by, bz = steps[j]["by"]
            bx -= self.shift[0]
            if grasp:
                by -= self.shift[1]
                t = 0.4 + math.hypot(bx, by) / CARRY
            else:
                by = max(0.0, by - self.shift[1]) if by > 0 else by
                t = abs(bx) / SPEED
            steps[j] = dict(steps[j], by=[round(bx, 3), round(by, 3), bz], t=round(t, 2))
        servo.skill = dict(servo.skill, steps=steps)
