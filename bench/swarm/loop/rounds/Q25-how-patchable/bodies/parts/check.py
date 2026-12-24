"""python check.py: runs the wiring on a made-up standing state and compares what each part touches with what its first lines declare."""
import random
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import controller  # noqa: E402


class Watched:
    """Passes everything on to the shared values and remembers who touched what."""
    def __init__(self, n):
        self.__dict__["n"], self.__dict__["who"] = n, None
        self.__dict__["got"], self.__dict__["set"] = {}, {}

    def __getattr__(self, k):
        if self.who:
            self.got.setdefault(self.who, set()).add(k)
        return getattr(self.n, k)

    def __setattr__(self, k, v):
        if self.who:
            self.set.setdefault(self.who, set()).add(k)
        setattr(self.n, k, v)


def declared(part):
    text = sys.modules[type(part).__module__].__doc__
    return {w: set(re.findall(r"\w+", " ".join(re.findall(rf"\b{w}\b(.*)", text)))) for w in ("reads", "writes")}


c = controller.Controller()
n = c.n = Watched(c.n)
for part in [c.robot, *c.reflexes]:
    for name in [m for m in dir(part) if not m.startswith("_") and callable(getattr(part, m)) and m != "reset"]:
        def wrapped(*a, f=getattr(part, name), who=type(part).__name__):
            before, n.__dict__["who"] = n.who, who
            try:
                return f(*a)
            finally:
                n.__dict__["who"] = before
        setattr(part, name, wrapped)
g = random.Random(1).gauss
for t in range(2500):
    e = lambda: round(g(0, .004), 5)
    s = dict(t=t, x=e(), y=e(), z=.9 + e(), vx=e(), vy=e(), vz=e(), roll=e(), pitch=e(), yaw=e(), wx=e(), wy=e(), wz=e(), q=[v + e() for v in [0, 0, -.12, .24, -.12, 0] * 2],
             dq=[e() for _ in range(12)], contact=[1, 1], goal=[4., 1.], status="down" if 1500 < t < 1600 else "ok")
    u = c.act(s)
    assert u is None or len(u) == 12 and all(abs(float(v)) <= 1 for v in u), (t, u)
bad = 0
for part in [c.robot, *c.reflexes]:
    who, d = type(part).__name__, declared(part)
    for what, seen in (("reads", n.got), ("writes", n.set)):
        extra = seen.get(who, set()) - d[what] - (d["writes"] if what == "reads" else set())
        if extra:
            bad += 1
            print(f"{who} {what} {', '.join(sorted(extra))} without saying so")
print("ok" if not bad else "undeclared values: fix the lines at the top of those files")
