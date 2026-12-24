"""Wobble board. Two skills, catch and hold; each bets on the next half second.

catch: the body starts 7 cm behind the ball. Bet: its weight is over the ball soon.
hold:  the weight is over the ball. Bet: it still is, with the board off the floor and the head up.
"""
from pathlib import Path

import numpy as np

from event import Body
from ppo import Policy

HERE = Path(__file__).parent
MIRRORED = True


class Skills:
    def __init__(self, model, data):
        self.ev = Body(model=model, datas=[data], train=False)
        kind = "hard" if self.ev.rolls else "simple"
        hands = ""
        nets = {k: HERE / f"{hands}{kind}_{k}.npz" for k in ("catch", "hold")}
        nets = {k: p if p.exists() else HERE / f"{hands}{kind}.npz" for k, p in nets.items()}
        self.nets = {k: Policy(p) for k, p in nets.items()}
        self.ev.begin(0); self.ev.read(0)
        self.ev.flip[0] = MIRRORED      # both views are legal; practice showed this one falls less

    def facts(self):
        e = self.ev
        gap = float(np.linalg.norm(e.com[0, :2] - e.ball_x[0, :2]))
        return {"up": bool(e.headz[0] > 1.8 and e.upright[0] > 0.8), "legal": not bool(e.over()[0]), "over_ball": gap < 0.05,
                "gap_cm": round(100 * gap, 1), "board_tilt_deg": round(float(np.degrees(np.arccos(min(1, e.board_R[0, 2, 2])))), 1),
                "ball_moved_cm": round(100 * float(np.linalg.norm(e.ball_x[0, :2])), 1), "half_s": int(e.t[0] // 25)}

    def propose(self, s):
        if not s["over_ball"]:
            return {"catch": {"act": "catch", "within": 50, "want": 1, "expect": {"over_ball": True, "up": True, "legal": True}}}
        return {"hold": {"act": "hold", "within": 26, "want": 1,
                         "expect": {"half_s": s["half_s"] + 1, "over_ball": True, "up": True, "legal": True}}}

    def act(self, command):
        e = self.ev
        out = e.rest.copy()
        out[e.act_id] = e.ctrl(self.nets[command](e.obs()))[0]
        return out

    def after(self):
        self.ev.read(0); self.ev.t += 1
