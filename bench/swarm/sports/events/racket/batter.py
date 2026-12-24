"""The bat body: watch the pitch, foresee where it crosses the bat's path, bend the learned swing to meet it there."""
import json
from pathlib import Path

import numpy as np

from arm import ARM, Arm, quintic
from flight import Flight, Tracker
from pitch import PLATE
from swing import HERE, Swing, Batter, ref


def terms(y, z):
    """What the swing's own systematic error may depend on: where the ball crosses."""
    y, z = np.clip(y / .12, -1.3, 1.3), np.clip((z - PLATE[2]) / .12, -1.3, 1.3)
    return np.array([1, y, z, y * y, z * z, y * z])


class Hitter(Batter):
    """Bends swing.json to each pitch. adapt=False swings the same way at an average moment, which is the baseline."""

    def __init__(self, rig, base=str(HERE / "base_bat.npz"), swing=str(HERE / "swing.json"), habit=str(HERE / "bat_habit.json"), adapt=True, tune=None, **over):
        super().__init__(rig, base)
        spec = json.loads(open(swing).read())
        self.habit = np.array(json.loads(Path(habit).read_text())) if habit and Path(habit).exists() else np.zeros((2, 6))
        self.sw, self.adapt = Swing(spec["z"]), adapt
        # where bat and ball should meet, seen from the stance's pelvis; how far the bat passes under the ball; clock and speed trims
        t = self.tune = {"drop": .012, "early": 0.0, "barrel": .08, "scale": 1.0, "loft": 0.0, "shift": [0, 0], **spec.get("tune", {}), **(tune or {})}
        self.lo, self.hi = rig.lo[ARM], rig.hi[ARM]
        self.back = np.clip(self.sw.back, self.lo + .05, self.hi - .05)
        self.arm, self.flight = Arm(rig, col=2), Flight("base", table=False)
        self.tr = Tracker(self.flight, spin_sd=20.0)
        self.stand_at = np.zeros(2)
        self.rehearse()
        # stand so that the rehearsed swing crosses the middle of the plate; `shift` was tuned on development pitches
        self.stand_at = PLATE[:2] - self.nominal[:2] + self.tune["shift"]

    def rehearse(self):
        """One swing at nothing. The hips turn and the joints lag in a repeatable way, so aim from what really happens."""
        r, t_c, s = self.rig, 1.0, None
        self.stand(self.sw.turn, self.back)
        path, self.trace = self.sw.path(t_c, self.lo, self.hi), []
        while r.t < t_c - 1e-6:
            s = r.see()
            self.trace.append((s["t"] - t_c, *s["pos"]))
            super().tick(s, path, t_c, self.sw)
            r.tick()
        s = r.see()
        self.trace, self.pose = np.array(self.trace + [(0.0, *s["pos"])]), (s["pos"], s["quat"], s["q"])
        self.lag, self.lag_v = s["q"][ARM] - self.sw.at, s["dq"][ARM] - self.sw.rate
        self.arm.body(*self.pose)
        self.nominal, self.axis, Jp, _ = self.arm.fk(s["q"][ARM], True)
        self.nominal, self.axis = self.nominal.copy(), self.axis.copy()
        self.v_arm = Jp @ s["dq"][ARM]

    def begin(self, seed=0):
        self.stand(self.sw.turn, self.back, seed, self.stand_at)
        self.tr.reset()
        self.plan, self.done, self.path = None, False, [(0.0, quintic(self.back, 0 * self.back, 0 * self.back, self.back, 0 * self.back, 0 * self.back, 1.0), 1.0)]
        self.thrown = None

    def new_ball(self, target=None):
        self.thrown = self.rig.t

    def meet(self):
        """When and where the ball crosses the plane in which the bat is fastest."""
        if self.tr.fit() is None:
            return None
        ts, o = self.tr.ahead(self.tr.T[0] + 1.4)
        k = np.argmax(o[:, 0] < self.x_hit)
        if not k:
            return None
        f = (o[k - 1, 0] - self.x_hit) / (o[k - 1, 0] - o[k, 0])
        return ts[k - 1] + f * (ts[k] - ts[k - 1]), o[k - 1] * (1 - f) + o[k] * f

    def react(self, s):
        """Every 10 ms: where will the ball be, where will the hip be, what joints put the bat there."""
        self.x_hit = PLATE[0]
        m = self.meet() if self.adapt else (self.thrown + .80, np.r_[PLATE, -11, 0, 0, 0, 0, 0])
        if m is None:
            return
        ahead, high = self.habit @ terms(*m[1][1:3])
        t_c, b = m[0] - self.tune["early"] + ahead / self.v_arm[0], m[1]      # a bat that gets ahead of the ball starts later
        left = t_c - s["t"]
        if left < .015:
            return
        # the pelvis will be where it was in rehearsal, plus however far it is from the rehearsed track now
        stray = s["pos"] - np.r_[self.stand_at, 0] - [np.interp(-left, self.trace[:, 0], self.trace[:, k]) for k in (1, 2, 3)]
        self.arm.body(self.pose[0] + np.r_[self.stand_at, 0] + stray, *self.pose[1:])
        real = self.pose[2][ARM]
        want = b[:3] - [0, 0, self.tune["drop"]]
        want[2] -= high
        far = (want - self.nominal - np.r_[self.stand_at, 0]) @ self.axis
        want = want - self.axis * np.clip(far, -self.tune["barrel"], self.tune["barrel"])      # any point of the barrel will do
        q, e, a = self.arm.ik(want, self.axis, real if self.plan is None else self.plan["real"], real, 15, wn=.1, waist=True)
        if e > .01:                                 # stuck: start again from the rehearsed pose and let the bat tilt
            q, e, a = min((q, e, a), self.arm.ik(want, self.axis, real, real, 40, wn=.03, waist=True), key=lambda k: k[1])
        _, _, Jp, _ = self.arm.fk(q, True)
        v = self.sw.rate + self.lag_v
        v = v + np.linalg.pinv(Jp, rcond=.1) @ (self.v_arm * self.tune["scale"] + [0, 0, self.tune["loft"]] - Jp @ v)
        at, rate = np.clip(q - self.lag, self.lo, self.hi), v - self.lag_v
        self.plan = {"t": m[0], "ball": b, "q": at, "dq": rate, "real": q, "miss_mm": e * 1e3, "tilt": a, "swing": t_c}
        now = ref(self.path, s["t"])
        moving = left < self.sw.T
        self.path = self.sw.path(t_c, self.lo, self.hi, at, rate, start=tuple(now) if moving else None, t0=s["t"])

    def tick(self, s):
        if self.thrown is not None and not self.done:
            fresh = self.tr.add(s["ball"])
            if (fresh and len(self.tr.T) >= 10 and self.k % 5 == 0) or (not self.adapt and self.plan is None):
                self.react(s)
            if self.plan and s["t"] > self.plan["t"]:
                self.done = True
        t_c = self.plan["swing"] if self.plan else s["t"] + 1.0
        sw = type("P", (), {"at": self.plan["q"], "rate": self.plan["dq"]}) if self.plan else self.sw
        super().tick(s, self.path, t_c, sw)
