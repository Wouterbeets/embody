"""What the parts share: the values in `n`, and promises that are checked while the robot walks.

Values in `n` (metres, radians, seconds, Newton; world frame unless it says otherwise; left = 0, right = 1; plane points are complex, x + iy)
  senses     pos vel (3 each), rpy, gyro (body frame), q dq (12 joints), contact (2), goal (2)
  physics    com com_vel, momentum (about the origin), mass, foot[side]: sole 0:3, its speed 3:6, rotation 6:15 (row by row), turning speed 15:18
             torque (12), load (vertical force per foot), accel (18, planned), fall_rate (1/s: how fast an unbalanced robot tips)
             speeds (18: of the pelvis, its turning in the world frame, joints), equation (their mass matrix, and the torques at rest)
             at_limit (12, s that each motor has been at its limit)
  walk       mode (init, stand, walk), stance (side that carries), since_step (s), steps, heading, turn (rad/s), speed (m/s, wanted)
             capture (where the robot is falling to), off_plan (capture minus where the plan has it), cop (wanted pressure point)
             phase (0 to 1 through the swing), step_time (s), foothold, foot_yaw, clearance (m, sideways bow of the swing foot)
             lifted_at (where the swinging foot left the ground), foot_ahead (m that feet land ahead of the plan, learned), foot_error (ahead, left, above its path)
  strength   knee (share of its torque each knee gives), knee_gain (command correction), weak (0 to 1: walking for a weak knee), trunk_mass (kg)
             strength (12, share of its torque each motor gives)
             gives (12, the same to reckon with, exactly 1 for a healthy motor), weak_hip (0 to 1: walking for a weak hip pitch motor), lean (rad, smoothed)
             cap (most any motor gives, share of its limit), tired (0 to 1: walking for a low cap)
             grip (friction of each foot), slippery (0 to 1 per foot: walking for a slippery foot)
  posture    height (wanted), raise_by, lower_by (m), stumble, slow (0 to 1), toe heel half_width (m, usable sole)
             carries (which feet press, as planned this tick), swings (the side in the air, -1 for none)
  wanted     trunk_acc (3), height_acc, swing_acc (6), knee_floor (2, least knee acceleration)
"""
from types import SimpleNamespace

DT = .002       # s per tick


class Promise:
    def __init__(self, name, expect, value, when=lambda n: True, until=None, within=0., hold=0., void=lambda n: False):
        self.name, self.expect, self.value, self.when, self.until, self.within, self.hold, self.void = name, expect, value, when, until, within, hold, void
        self.age = self.held = None             # None: not open
        self.kept = self.missed = 0

    def tick(self, n):
        """Returns the value seen when the promise is lost at this tick, otherwise None."""
        if self.age is None:
            if self.when(n) and not self.void(n):
                self.age = self.held = 0.
            else:
                return None
        else:
            self.age += DT
        if self.void(n):
            self.age = None
            return None
        good, late = self.expect(n), self.age >= self.within
        if self.until and not self.until(n) and not late:
            return None                         # not read yet
        if good:
            self.held += DT
            if self.held >= self.hold:
                self.kept, self.age = self.kept + 1, None
            return None
        if self.held == 0. and not late and not self.until:
            return None                         # may still come true
        self.missed, self.age = self.missed + 1, None
        return self.value(n)


class Ledger:
    """All promises of all parts. Only watches."""
    def __init__(self, parts):
        self.promises = [p for part in parts for p in getattr(part, "PROMISES", ())]
        self.t, self.lost = 0., {}

    def tick(self, n):
        self.t += DT
        for p in self.promises:
            v = p.tick(n)
            if v is not None:
                self.lost[p.name] = self.t, v

    def drop(self):
        """After a fall nothing that was open can be judged."""
        for p in self.promises:
            p.age = None

    def note(self):
        return {"lost": {k: v if isinstance(v, str) else round(v, 3) for k, (t, v) in self.lost.items() if self.t - t < 1.},
                "missed/kept": {p.name: f"{p.missed}/{p.kept}" for p in self.promises if p.missed}}


def shared():
    return SimpleNamespace(mode="init", weak=0., clearance=0., slow=0., foot_ahead=.04, knee=[1., 1.], knee_gain=[1., 1.], trunk_mass=31., grip=[.6, .6], slippery=[0., 0.], strength=[1.] * 12, gives=[1.] * 12, weak_hip=0., lean=0., cap=1., tired=0., at_limit=[0.] * 12)


def clip(x, a, b):
    return a if x < a else b if x > b else x
