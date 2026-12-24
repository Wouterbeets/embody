"""The athlete: fast learned skills, and bets about what each one does next. embody.Loop picks and settles them."""
from pathlib import Path

import numpy as np

from field import Jump, StandLong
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


class Skills:
    NETS = {"run": "sprint.npz", "spring": "standing.npz", "leap": "running.npz", "over": "high.npz"}

    def __init__(self, ev, event):
        self.ev, self.event, self.nets = ev, event, {}

    def facts(self):
        e = self.ev
        x, v = float(e.qpos[0, 0]), float(e.qvel[0, 0])
        return {"up": not bool(e.fallen()[0]), "mark": int(x // 10), "speed": round(v, 2), "x": round(x, 2),
                "near": self.event in JUMP_AT and x > JUMP_AT[self.event], "airborne": bool(e.air[0] and not e.landed[0]),
                "landed": bool(e.landed[0])}

    def propose(self, s):
        if self.event == "standing" and not s["landed"]:
            return {"spring": {"act": "spring", "within": 100, "want": 1, "expect": {"landed": True, "up": True}}}
        if s["near"] and not s["landed"]:
            skill = "leap" if self.event == "running" else "over"
            return {skill: {"act": skill, "within": 90, "want": 1, "expect": {"landed": True, "up": True}}}
        if self.event == "standing" or s["landed"]:
            return None
        if self.event == "sprint":
            slow = s["speed"] < 4
            return {"start" if slow else "sprint": {"act": "run", "within": 170 if slow else 100, "want": 1, "expect": {"mark": s["mark"] + 1, "up": True}}}
        return {"run-up": {"act": "run", "within": 400, "want": 1, "expect": {"near": True, "up": True}}}

    def act(self, skill):
        if skill not in self.nets:
            self.nets[skill] = Policy(HERE / self.NETS[skill])
        self.ev.mode, self.ev.lopsided = skill, StandLong.lopsided if skill == "spring" else 1.0
        self.ev.command()
        o = self.ev.obs()
        net = self.nets[skill]
        return net(o[:, :len(net.mean)])
