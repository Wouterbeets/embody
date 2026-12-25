"""Looking around with the waist while the feet stay.

Contract
  Inputs   ask(high) on every tick a rung wants to look (`eye.look`, from `task_approach.py`); ctx.balance for the legs.
  Outputs  ask returns True once a full sway has been seen. propose: the bet "gaze" of tier TIER, kept when derived.gaze_home comes true.
  Start    The first ask. End: when nobody asks any more the waist returns over RAMP ticks, then `home` is True for one tick.
  Failure  A fall, a get-up or missing legs reset it, without a proposal.
  Used by  `vision.py` (propose, look, gaze_home); `task_approach.py` waits for its True before the next viewpoint.
  Numbers  BACK, SWAY (rad), RAMP, PERIOD (ticks), TIER (navigation 2, a reaching hand 2.5).
"""
import math


def ease(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3.0 - 2.0 * x)


class Gaze:
    """Moves the camera with the waist while the feet stay: leaning back lifts the view above 1.2 m, swaying gives parallax.
    A rung that wants to look calls ask() every tick; when it stops asking, the waist returns before anyone walks on."""
    BACK, SWAY, RAMP, PERIOD = -0.34, 0.20, 400, 1200          # rad (gravity adds ~0.08 to the lean), rad, ticks, ticks
    TIER = 2.2                                                 # above navigation, below a reaching hand

    def __init__(self, ctx):
        self.ctx = ctx
        self.reset()

    def reset(self):
        self.level, self.t, self.base, self.pitch, self.want, self.home = 0.0, 0, None, 0.0, False, False

    def ask(self, high):
        """high: look at things above the camera. Returns True once a full sway has been seen."""
        self.want = True
        if self.level == 0.0:
            self.pitch = self.BACK if high else -0.05
        return self.t >= self.RAMP + self.PERIOD

    def propose(self, state):
        want, self.want = self.want, False
        body, d = self.ctx.balance, state["derived"]
        if body is None or d["down"] or not body.free(state):
            self.reset()
            return None
        if not want and self.level == 0.0:
            return None
        if self.base is None:
            self.base = list(state["motors"]["q"][12:29])
        self.level = max(0.0, min(1.0, self.level + (1.0 if want else -1.0) / self.RAMP))
        self.t += 1
        k, up = ease(self.level), list(self.base)
        up[0], up[2] = up[0] * (1 - k), up[2] * (1 - k) + self.pitch * k
        up[1] = up[1] * (1 - k) + k * self.SWAY * math.sin(2 * math.pi * self.t / self.PERIOD)
        act = body.act(state, body.stand(state, up))
        if self.level == 0.0:
            self.reset()
            self.home = True
        return {"gaze": {"act": act, "expect": {"derived.gaze_home": True}, "within": 6000, "want": 0.8,
                         "role": "look", "tier": self.TIER}}
