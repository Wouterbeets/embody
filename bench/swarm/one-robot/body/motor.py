"""The one body: the kitchen champion's (kitchen_motor.py, unchanged) with two more rungs, a director and a throw, under the same single loop.

The director goes first each tick: it decides which job the rest of the body is on, so the rungs below never notice that they share a house.
"""
import kitchen_motor
from kitchen_motor import *  # noqa: F401,F403

kitchen_motor.RUNGS = (("director", "director", "Director"), *kitchen_motor.RUNGS, ("hoops", "hoops", "Hoops"))
FORGETFUL = ("eye", "task", "nav", "balance", "getup", "plant", "hoops")       # what starts afresh with a new job when the map is kept


class Body(kitchen_motor.Body):
    def observe(self, state, mem=None):
        d = self.ctx.director
        if d is not None:
            d.lead(state)
        super().observe(state, mem)

    def reset(self, reason):
        d = self.ctx.director
        if reason == "episode" and d is not None and d.lesson("map"):
            keep = {n: r for n, r in self.ctx.modules.items() if n not in FORGETFUL}
            for n in keep:
                del self.ctx.modules[n]
            try:
                super().reset(reason)
            finally:
                self.ctx.modules = {n: {**self.ctx.modules, **keep}[n] for n in ORDER(self, keep)}
        else:
            super().reset(reason)

    def after_step(self, step, mem=None):
        super().after_step(step, mem)
        d = self.ctx.director
        if d is not None and step.get("bet"):           # for the log and the film: which job this is for
            step["bet"] = {**step["bet"], "doing": d.step and d.step["do"], "mode": d.mode, "ended": d.over, "said": d.said}
            d.said = []


def ORDER(body, keep):
    """The rungs in the order they were built: observation order matters."""
    have = {**body.ctx.modules, **keep}
    return [n for n in dict.fromkeys(r[0] for r in kitchen_motor.RUNGS) if n in have]
