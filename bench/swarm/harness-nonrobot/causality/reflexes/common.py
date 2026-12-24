"""Shared by the reflexes: parameters, acts, and hypothesis ids that expire."""
import json
from pathlib import Path


def params(**defaults):
    p = Path(__file__).with_name("params.json")
    return {**defaults, **(json.loads(p.read_text()) if p.exists() else {})}


def route(state, impl):
    return {"acts": [{"a": "route", "job": state["job"], "impl": impl}]}


class Ids:
    """`fast_X` renamed on a clock, so a new name starts from the Laplace prior.

    epoch: a new name every `epoch` ticks (a tumbling window on the lifetime score).
    rearm: a new name when no fast receipt for the format has come for `rearm` ticks.
    0 turns either off. Uses only the counters the world shows.
    """

    def __init__(self, epoch=0, rearm=0):
        self.epoch, self.rearm = epoch, rearm
        self.seen, self.last, self.gen = {}, {}, {}

    def __call__(self, state):
        x, t = state["format"], state["tick"]
        for f in "ABC":
            n = state[f"fast_ok_{f}"] + state[f"fast_fail_{f}"]
            if self.seen.get(f) != n:
                self.seen[f], self.last[f] = n, t
        if self.rearm and t - self.last[x] >= self.rearm:
            self.gen[x], self.last[x] = self.gen.get(x, 0) + 1, t
        e = t // self.epoch if self.epoch else 0
        return f"fast_{x}.{self.gen.get(x, 0)}.{e}"


def safe(state, want):
    """Always right by construction; its bet is withdrawn unscored at the next visit, so it never blocks."""
    x = state["format"]
    return {"act": route(state, "safe"), "want": want, "expect": {f"fmt_ok_{x}": state[f"fmt_ok_{x}"] + 1},
            "void": {"format": x}}
