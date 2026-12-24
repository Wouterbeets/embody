"""Does a new process pick up where the old one was cut off?  python bench_restart.py BODY KIT/rig

Three cuts, each without a goodbye: standing under a push, a hand over the worktop, lying down. After each the new Servo must know what the old one
knew (axis, counter, trust, tries, goal number, the hand that is out), must not count a result twice, and the robot must not fall.
The mid-walk cut needs a walk part and is run by bench_tasks.py --restart.
"""
import json, os, sys, tempfile
os.environ.setdefault("EYE", "stand-in")
from pathlib import Path
BODY, RIG = (os.path.abspath(p) for p in sys.argv[1:3])
sys.path[:0] = [BODY, RIG]
os.environ["G1_SPEC"] = RIG + "/spec.json"
from g1_world import World
from servo import Servo


def cut(name, setup, act, before, after, check):
    home = tempfile.mkdtemp()
    w = World(); s = setup(w); s["task"] = {"name": "PickPlaceCounterToSink", "success": False}
    a = Servo(home)
    act(a)
    def go(sv, n):
        nonlocal s
        for _ in range(n):
            s["task"] = {"name": "PickPlaceCounterToSink", "success": False}
            c = sv.tick(s); w.command(c); s = w.step()
    go(a, before)
    knew = a.body.record()
    b = Servo(home)                                    # the old one is simply gone
    go(b, 1)
    knows = b.body.record()
    ok = check(knew, knows, b)
    go(b, after)
    print(json.dumps({"cut": name, "same_scene": b.restored, "knows": ok, "falls": w.falls, "errors": sum("rung_error" in l for l in open(home + "/events.jsonl")), "z": s["body"]["pelvis_pos"][2]}), flush=True)
    return b.restored and ok and w.falls == 0


def seed_memory(sv):
    """Things only an earlier life could know."""
    k = sv.body.loop.kernel.score
    k["tasks.sweep"], k["walk.goal"] = [4, 2], [9, 1]
    sv.body.loop.count = 13


def hand_out(sv):
    seed_memory(sv)
    import tasks
    t, seen = sv.body.ctx.modules["tasks"], {}
    find = t._find
    t._find = lambda ctx, sure: (((0.20, 0.18, 0.95), 0.01, 9), ((-0.35, 0.34, 0.92), 0.01, 9))
    old = t.observe
    def observe(ctx):
        old(ctx)
        t.counter.front = t.counter.front or 0.24
    t.observe = observe


same = lambda a, b, *keys: all(a["modules"]["tasks"][k] == b["modules"]["tasks"][k] for k in keys)
trusts = lambda a, b: a["trust"]["score"] == b["trust"]["score"]
if __name__ == "__main__":
    r = [cut("lying down", lambda w: w.reset_floor(yaw=1.0), seed_memory, 700, 500, lambda a, b, sv: trusts(a, b) and same(a, b, "axis", "origin")),
         cut("standing", lambda w: w.reset_stand(), seed_memory, 900, 1500, lambda a, b, sv: trusts(a, b) and same(a, b, "axis", "origin", "front")),
         cut("hand out", lambda w: w.reset_stand(), hand_out, 1900, 2500, lambda a, b, sv: a["modules"]["tasks"]["out"] is not None and trusts(a, b) and same(a, b, "axis", "front", "tries", "last", "out") and sv.body.ctx.modules["tasks"].phase in ("return", "fold"))]
    print("SUMMARY", f"{sum(r)}/{len(r)}")
