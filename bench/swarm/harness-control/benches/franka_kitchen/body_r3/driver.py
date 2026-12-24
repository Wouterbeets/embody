"""Runs one strategy at a time and turns it into joint commands. Holds position when there is nothing to do."""
import numpy as np
from arm import fk, ik_step, rot, Servo
from tasks import ALL

NOM = np.array([0.1, -.6, .8, -2.2, .3, 1.3, 1.6])

class Driver:
    def __init__(self):
        self.key = self.next = self.t = self.qd = self.x0 = self.I0 = None
        self.wait = None; self.late = 0; self.i = self.n = 0; self.servo, self.info, self.grip = Servo(), "", -1

    def finished(self): return self.key is None or self.i >= len(ALL[self.key[0]])

    def command(self, s, plan, start=0):
        """`plan` = strategy id, `start` = tick it was chosen (a new start of the same plan runs it again)."""
        q = np.array(s["robot"]["q"][:7])
        if self.t is None or s["t"] < self.t: self.__init__(); self.qd = q.copy()
        self.t = s["t"]
        want = (plan, start) if plan else None
        if want != self.key and want is not None:
            old = self.key
            if old and not self.finished() and not s["done_" + old[0].split("/")[0]]:   # it failed: only back away
                last = len(ALL[old[0]]) - 1
                if self.i < last: self.i, self.n = last, 0
            self.late = self.late + 1 if self.key == old and self.wait == want else 0; self.wait = want
            if old and self.late > 6 and self.i < len(ALL[old[0]]) - 1: self.i, self.n = len(ALL[old[0]]) - 1, 0   # r3: grip slipped after success: stop following through
            if self.finished(): self.key, self.i, self.n = want, 0, 0                   # else follow through first
        st = ALL[self.key[0]] if self.key else []
        x = fk(q)[0]
        while self.i < len(st):
            g = st[self.i]; p = g["p"](s) if callable(g["p"]) else g["p"]
            if g["rel"]:
                if self.n == 0: self.x0 = x.copy()
                p = p + self.x0
            arrived = np.linalg.norm(p - x) < g["tol"] and (g["tol"] > .02 or np.abs(s["robot"]["dq"][:7]).max() < .35)
            over = g["end"](s) if g["end"] else (arrived and self.n >= g["hold"])
            if not (over or self.n > g["max"]): break
            if g["end"] and self.I0 is not None: self.servo.I = self.I0.copy()   # drop the force wound up in contact
            self.i += 1; self.n = 0
        self.info = f"{plan}#{self.i}.{self.n}"
        if self.i < len(st):
            if g["end"] and self.n == 0: self.I0 = self.servo.I.copy()
            self.n += 1; self.grip = g["grip"]
            nq = ik_step(self.qd, p, rot(g["z"], g["y"](s) if callable(g["y"]) else g["y"]), vmax=g["v"], wr=g["wr"], free=g["free"], qn=NOM)
            self.qd = q + np.clip(nq - q, -.22, .22)     # leash: the reference never runs far ahead of a blocked arm
        return self.servo(q, self.qd, self.grip)
