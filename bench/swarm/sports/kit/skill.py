"""A trained event policy as one skill of a body: the training code's own observation, on the referee's body."""
import numpy as np

from ppo import Policy


class Net:
    def __init__(self, event_cls, path, model, data):
        self.ev = event_cls(model=model, datas=[data], train=False)
        self.pi, self.ev.train = Policy(path), False
        self.ev.begin(0); self.ev.read(0)

    def act(self):
        """Joint targets in the model's own actuator order (hands at rest)."""
        q = self.ev.ctrl(self.pi(self.ev.obs()))[0]
        out = self.ev.rest.copy()
        out[self.ev.act_id] = q
        return out

    def after(self):
        self.ev.read(0); self.ev.t += 1
