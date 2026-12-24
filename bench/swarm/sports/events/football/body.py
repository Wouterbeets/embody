"""The player: learned skills, facts about the last kick, and a bet on every step of it. embody.Loop (kit/embody.py) decides."""
import json
from pathlib import Path

import numpy as np

from flight import aim, carry, cross
from kick import Striker
from pitch import BALL_R, FOOT, LIMB
from ppo import Policy

HERE = Path(__file__).parent
AIM = json.loads((HERE / "aim.json").read_text()) if (HERE / "aim.json").exists() else {}


class Kicker:
    """One kick. facts() -> propose(facts) -> act(command), every 20 ms."""

    def __init__(self, robot, physics, target=None, net="strike.npz", shift=0):
        """target: (y, z) on the goal plane, or None to kick as far as possible. shift: which touch bits are ours."""
        self.s, self.p, self.r, self.pi, self.shift = Striker(robot, physics), physics, robot, Policy(HERE / net), shift
        self.target, self.plan, self.t, self.launch, self.touches, self.gap = target, None, 0, None, 0, 9
        self.lost = 0

    def arms(self):
        """Ways to take this kick: launch speed and run-up speed."""
        if self.target is None:
            return {f"long-{k}": v for k, v in AIM.get("long", {"a": {"pace": 3.0}}).items()}
        height = "high" if self.target[1] > 0.4 else "low"
        return {f"{height}-{k}": v for k, v in AIM.get(height, {"a": {"speed": 10.0, "pace": 3.0}}).items()}

    def facts(self):
        f = {"up": bool(self.r.pos[0, 2] > 0.55 and self.r.R[0, 2, 2] > 0.7), "kick": self.plan is not None,
             "struck": bool(self.s.t0[0] >= 0), "launch": None, "line": None, "over": bool(self.t >= self.end())}
        if self.launch is not None:
            v, w = self.launch, self.s.want[0]
            if self.target is None:
                f["launch"] = "far" if carry(v[None])[0] > AIM.get("far", 8.0) else "short"
            else:
                turn = np.degrees(np.arctan2(v[1], v[0]) - np.arctan2(self.goal[1], self.goal[0]))
                f["launch"] = "true" if abs(turn) < 4 else "left" if turn > 0 else "right"
                y, z, _ = cross(self.from_[None], v[None], self.line)[0]
                f["line"] = "wide" if not np.isfinite(y) or np.hypot(y - self.target[0], z - self.target[1]) > 0.5 else "target"
        return f

    line = 8.0667

    def end(self):
        return 600 if self.s.t0[0] < 0 else self.s.t0[0] + 100

    def propose(self, f):
        if f["over"]:
            return None
        if not f["struck"]:
            return {k: {"act": {"kick": k}, "expect": {"struck": True, "up": True}, "within": 200, "want": 1} for k in self.arms()}
        hold, key = {"kick": self.plan}, self.plan
        if f["launch"] is None:
            good = {"launch": "far"} if self.target is None else {"launch": "true"}
            return {f"{key}:launch": {"act": hold, "expect": good, "within": 6, "want": 1}}
        if self.t < self.s.t0[0] + 98:
            good = {"up": True, "over": True} if self.target is None else {"up": True, "over": True, "line": "target"}
            return {f"{key}:finish": {"act": hold, "expect": good, "within": 110, "want": 1}}
        return None

    def act(self, command):
        if command and self.plan is None:
            self.plan = command["kick"]
            a = self.arms()[self.plan]
            if self.target is None:
                want = np.array([1.0, 0.0, 0.7]) * 15
                self.goal = want
            else:
                self.goal = aim(self.target[0], self.target[1], a["speed"], self.line)
                turn, lift = np.radians(a.get("turn", 0.0)), a.get("lift", 0.0)          # corrections learned from lost bets
                c, s = np.cos(turn), np.sin(turn)
                want = np.array([c * self.goal[0] - s * self.goal[1], s * self.goal[0] + c * self.goal[1], self.goal[2] + lift])
            self.s.reset(0, want, a["pace"], self.p.ball[0, :2].copy())
            self.s.g.cmd[0], self.s.g.fresh[0] = self.s.command()[0], False
        if self.plan is None:
            self.s.g.tick(np.zeros((1, 3)))
        return self.s.g.targets(self.pi(self.s.obs().astype(np.float32)))

    def after(self):
        self.t += 1
        ours = (int(self.p.touch[0]) >> self.shift) & (FOOT | LIMB)
        if ours and self.gap > 5 and self.s.t0[0] >= 0 or ours and self.touches == 0:
            self.touches += 1                                                     # touches within 0.1 s are one kick
        self.gap = 0 if ours else self.gap + 1
        self.s.watch(np.array([self.t]))
        if self.launch is None and self.s.t0[0] >= 0 and self.t >= self.s.t0[0] + 3:
            self.launch, self.from_ = self.p.ball_v[0].copy(), self.p.ball[0].copy()
