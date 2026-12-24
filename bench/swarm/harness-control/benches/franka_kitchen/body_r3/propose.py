"""Kitchen reflex. subject "plan": which strategy, staked on done_<task> within N ticks. subject "arm": joint commands.
Without subjects (one line per tick) config "style" picks the workaround: "tick" or "bet"."""
import json, os
from driver import Driver
from tasks import STRATEGIES, RIVALS

C = {"style": "tick", "rivals": False, "gate": True, "rival_want": .9, "main_want": 1.0, "chunk": 1, "void": {"t": 0}}
_p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
if os.path.exists(_p): C.update(json.load(open(_p)))
ORDER = C.get("order") or [k.split("/")[0] for k in STRATEGIES]
WITHIN = dict(microwave=75, kettle=60, bottom_burner=90, top_burner=65, light_switch=60, slide_cabinet=75, hinge_cabinet=100)
WITHIN.update(C.get("within", {}))
# r2: hh's `until` is level-triggered, so one that already holds when staked would kill the bet on its first observation
UNTIL = lambda s: {} if s["stalled"] else {"until": {"stalled": True}}
drv = Driver()
M = {"queue": list(ORDER), "last": None, "t": None, "cur": None, "start": 0}

def undone(s):
    if M["t"] is None or s["t"] < M["t"]: M.update(queue=list(ORDER), last=None, cur=None)
    M["t"] = s["t"]
    k = M["last"]                                    # asked again while the last task is open: that bet was missed
    if k and not s["done_" + k] and k in M["queue"]: M["queue"].remove(k); M["queue"].append(k)
    return [k for k in M["queue"] if not s["done_" + k]]

def options(k):
    o = [(p, C["main_want"]) for p in STRATEGIES if p.startswith(k + "/")]
    return o + [(p, C["rival_want"]) for p in RIVALS if p.startswith(k + "/")] if C["rivals"] else o

def plan_bets(s):
    todo = undone(s)
    if not todo: M["last"] = None; return None
    M["last"] = todo[0] if C["gate"] else None
    if not C["gate"]: todo = [k for k in ORDER if not s["done_" + k]]
    bets = {}
    for i, k in enumerate(todo[:1] if C["gate"] else todo):
        for p, w in options(k):
            bets[p] = {"act": {"plan": p}, "expect": {"done_" + k: True}, "within": WITHIN[k], "want": round(w * (1 - .1 * i), 3),
                       "void": C["void"], **UNTIL(s)}
    return bets

def own_plan(s):
    """One-line-per-tick mode: the body has to keep the plan, its age and its deadline itself."""
    k = M["cur"]
    if M["t"] is None or s["t"] < M["t"] or k is None or s["done_" + k] or s["t"] - M["start"] >= WITHIN[k]:
        todo = undone(s); M["last"] = M["cur"] = todo[0] if todo else None; M["start"] = s["t"]
    M["t"] = s["t"]
    return options(M["cur"])[0][0] if M["cur"] else None

def propose(s):
    if s.get("subject") == "plan": return plan_bets(s)
    if s.get("subject") == "arm":
        u = drv.command(s, s["plan"], s["t"] - s["plan_age"])
        return {"arm": {"act": {"u": u}, "expect": {"t": s["t"] + 1}, "void": {"t": 0}}}
    plan = own_plan(s); act = {"u": drv.command(s, plan, M["start"]), "plan": plan}
    if plan is None: return {"hold": {"act": act, "expect": {"t": s["t"] + 1}, "void": {"t": 0}}}
    k = plan.split("/")[0]
    if C["style"] == "bet":        # the documented use: one bet per task
        return {plan: {"act": act, "expect": {"done_" + k: True}, "within": WITHIN[k], "void": C["void"], **UNTIL(s), **({"steer": True} if C.get("steer") else {})}}
    bets = {"arm": {"act": act, "expect": {"t": s["t"] + C["chunk"]}, "within": C["chunk"], "want": .5, "void": {"t": 0}}}
    if s["t"] - M["start"] == WITHIN[k] - 1:                       # deadline: now the task claim itself is due next tick
        bets = {plan: {"act": act, "expect": {"done_" + k: True}, "void": {"t": 0}}}
    return bets
