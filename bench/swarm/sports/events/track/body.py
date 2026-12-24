"""The athlete: fast learned skills, and bets about what each one does next. embody.Loop picks and settles them."""
from pathlib import Path

import numpy as np

from field import Jump, StandLong
from imagine import Imagination
from ppo import Policy

HERE = Path(__file__).parent
JUMP_AT = {"running": -5.0, "high": -4.0}       # m before the line where the jump skill takes over from the run


class World(Jump):
    """One robot under the referee, with the senses of every skill."""

    MODELS = 1
    mode = "run"

    def place(self, event, height):
        self.event, self.h[:] = event, height
        self.x0 = {"sprint": -0.17, "standing": -0.17, "running": -20.0, "high": -10.0}[event]
        self.reset(0)

    def reset_state(self, i):
        self.begin(i)
        d, a = self.d[i], self.rng.uniform(-0.05, 0.05) / 2
        d.qpos[0] = getattr(self, "x0", 0)
        d.qpos[1] = self.rng.uniform(-0.05, 0.05)
        d.qpos[3:7] = np.cos(a), 0, 0, np.sin(a)
        self.phase[i] = 0

    def still(self):
        return np.ones(1, bool) if self.mode == "spring" else super().still()

    def command(self):
        super().command()
        if self.mode in ("spring", "stand"):
            self.cmd[:] = 0
        if self.mode == "catch":                       # brake down a ramp, then stand
            v = np.hypot(self.qvel[:, 0], self.qvel[:, 1])
            self.cmd[:] = 0
            self.cmd[:, 0] = np.where(v > 1.2, v - 1.2, 0)


class Skills:
    NETS = {"run": "sprint.npz", "spring": "standing.npz", "leap": "running.npz", "over": "high.npz", "catch": "pace.npz"}
    THINK, FULL = True, True
    ABSORB = 15                     # decisions the jump skill keeps after touching down

    def __init__(self, ev, event):
        self.ev, self.event, self.nets, self.plan = ev, event, {}, None
        self.touched = False

    def facts(self):
        e = self.ev
        jump = self.event != "sprint"
        self.touched |= bool(e.info[0, 5])
        x, v = float(e.qpos[0, 0]), float(e.qvel[0, 0])
        return {"up": not bool(e.fallen()[0]), "mark": int(x // 10), "speed": round(v, 2), "x": round(x, 2),
                "near": self.event in JUMP_AT and x > JUMP_AT[self.event], "airborne": bool(e.air[0]),
                "landed": bool(jump and e.landed[0]), "absorbed": bool(jump and e.landed[0] and e.since[0] >= self.ABSORB),
                "as_planned": self.as_planned(),
                "still": bool(np.hypot(*e.qvel[0, :2]) < 0.3)}

    def as_planned(self):
        """Did the jump come out as imagined: within 30 cm of the distance, or over the bar without touching it?"""
        e, p = self.ev, self.plan
        if not p or not e.landed[0]:
            return False
        return bool(e.distance()[0] >= p["expected"] - 0.3) if self.event == "running" else not self.touched

    def propose(self, s):
        jump = {"standing": "spring", "running": "leap", "high": "over"}.get(self.event)
        if s["landed"] and not s["absorbed"]:
            return {"absorb": {"act": jump, "within": self.ABSORB + 1, "want": 1, "expect": {"absorbed": True, "up": True}}}
        if s["landed"] or s["mark"] >= 10:
            if (HERE / self.NETS["catch"]).exists() and not s["still"]:
                return {"catch": {"act": "catch", "within": 90, "want": 1, "expect": {"still": True, "up": True}}}
            return None
        if self.event == "standing" and not s["landed"]:
            return {"spring": {"act": "spring", "within": 100, "want": 1, "expect": {"landed": True, "up": True}}}
        if s["near"] and not s["landed"]:
            skill = "leap" if self.event == "running" else "over"
            return {skill: {"act": skill, "within": 90, "want": 1, "expect": {"landed": True, "up": True, "as_planned": True}}}
        if self.event == "sprint":
            slow = s["speed"] < 4
            return {"start" if slow else "sprint": {"act": "run", "within": 170 if slow else 100, "want": 1, "expect": {"mark": s["mark"] + 1, "up": True}}}
        return {"run-up": {"act": "run", "within": 400, "want": 1, "expect": {"near": True, "up": True}}}

    def act(self, skill):
        if skill not in self.nets:
            self.nets[skill] = Policy(HERE / self.NETS[skill])
        self.ev.mode, self.ev.lopsided = skill, StandLong.lopsided if skill == "spring" else 1.0
        self.ev.command()
        if skill in ("leap", "over") and self.plan is None:
            aim, far, board = Imagination(self.event, self.nets[skill], float(self.ev.h[0]), full=self.FULL).think(self.ev) if self.THINK else (0.0, 0.0, 0.0)
            self.ev.aim[:], self.plan = aim, {"aim": round(aim, 2), "expected": round(far, 2), "expected_takeoff": round(board, 2)}
        o = self.ev.obs()
        net = self.nets[skill]
        return net(o[:, :len(net.mean)])
