"""Wobble board. Two skills, catch and hold; each bets on the next half second.

catch: the body starts 7 cm behind the ball. Bet: within two seconds it is calm, half a second with its weight
       over the ball and hardly moving. Switching any earlier, mid-swing, throws the catch away.
hold:  the body is calm. Bet: its weight is still over the ball half a second later, board off the floor, head up.
"""
from pathlib import Path

import numpy as np

from event import Body
from ppo import Policy

HERE = Path(__file__).parent
WIDER, AHEAD = 3.0, 2.0     # rad of hip per metre the feet have drifted apart, sideways and fore-aft


def stance(e):
    """Left sole minus right sole as the board sees them: (fore-aft, sideways) in metres."""
    return ((e.feet[0, 0] - e.feet[0, 1]) @ e.board_R[0])[:2]


class Skills:
    def __init__(self, model, data):
        self.ev = Body(model=model, datas=[data], train=False)
        kind = "hard" if self.ev.rolls else "simple"
        kind += "_hands" if model.nu > 19 else ""
        nets = {k: HERE / f"{kind}_{k}.npz" for k in ("catch", "hold")}
        nets = {k: p if p.exists() else HERE / f"{kind}.npz" for k, p in nets.items()}
        self.nets = {k: Policy(p) for k, p in nets.items()}
        self.ev.begin(0); self.ev.read(0)
        self.stance = None              # how the feet stood when the hold began
        self.quiet = 0                  # steps in a row with the weight over the ball and hardly moving; 25 are calm

    def facts(self):
        e = self.ev
        gap = float(np.linalg.norm(e.com[0, :2] - e.ball_x[0, :2]))
        return {"up": bool(e.headz[0] > 1.8 and e.upright[0] > 0.8), "legal": not bool(e.over()[0]), "over_ball": gap < 0.05,
                "calm": self.quiet >= 25,
                "gap_cm": round(100 * gap, 1), "board_tilt_deg": round(float(np.degrees(np.arccos(min(1, e.board_R[0, 2, 2])))), 1),
                "ball_moved_cm": round(100 * float(np.linalg.norm(e.ball_x[0, :2])), 1), "half_s": int(e.t[0] // 25)}

    def propose(self, s):
        if not s["calm"]:
            return {"catch": {"act": "catch", "within": 100, "want": 1, "expect": {"calm": True, "up": True, "legal": True}}}
        return {"hold": {"act": "hold", "within": 26, "want": 1,
                         "expect": {"half_s": s["half_s"] + 1, "over_ball": True, "up": True, "legal": True}}}

    def act(self, command):
        e = self.ev
        out = e.rest.copy()
        q = e.ctrl(self.nets[command](e.obs()))[0]
        if command == "hold" and not e.rolls:
            # The soles creep about 1 cm/s on the board, and after 10 s a foot is off centre. The two hips pull the feet
            # back together; equal and opposite, so the balance itself is not disturbed.
            now = stance(e)
            if self.stance is None:
                self.stance = now
            ahead, wider = np.clip(now - self.stance, -0.1, 0.1)
            q[[1, 6]] += np.array([-1, 1]) * WIDER * wider       # hip roll, left and right
            q[[2, 7]] += np.array([1, -1]) * AHEAD * ahead       # hip pitch
            q = np.clip(q, e.lo, e.hi)
        out[e.act_id] = q
        return out

    def after(self):
        e = self.ev
        e.read(0); e.t += 1
        if self.quiet < 25:
            still = np.linalg.norm(e.com[0, :2] - e.ball_x[0, :2]) < 0.03 and np.linalg.norm(e.com_v[0, :2]) < 0.1
            self.quiet = self.quiet + 1 if still else 0
