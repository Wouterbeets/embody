"""Reflex for bench/evo_slot. Search and resolve are the published control.py, unmodified.
Only policy.json (which the mind edits) can change a route, as in the published run."""
import json, os, pickle
from control import Search, resolve

HERE = os.path.dirname(os.path.abspath(__file__))
policy = json.load(open(os.path.join(HERE, "policy.json")))
snap = os.path.join(HERE, "search.pkl")
learner = pickle.load(open(snap, "rb")) if os.path.exists(snap) else Search()
low = 0


def frame(s, evolve=True):
    t = s["t"]
    active = policy if t >= policy["from"] else policy["previous"]
    tune = learner.propose(t, s["echo"]) if evolve else None
    version, caps = resolve(t, tune, active["caps"])
    return {"version": version, "caps": caps, "routes": active["routes"]}


def settled(s):
    """Will the next echo (window t-2) have run under the current policy?"""
    return s["t"] - 2 >= policy["from"]


def may_ask_capacity(s):
    return policy["wakes"] < 2 and s["t"] >= policy["from"] and s["t"] - policy["from"] >= 35


def alarm(s, evolve=True):
    """The published alarm, computed privately; hh only sees 'no bet' (wake: empty)."""
    global low
    t, e = s["t"], s["echo"]
    act = frame(s, evolve)
    low = low + 1 if e and e["score"] < 0.78 else 0
    fault = e and e["errors"] and e["routes"] == act["routes"]
    if policy["wakes"] < 3 and t >= policy["from"] and (fault or (low >= 14 and may_ask_capacity(s))):
        return {}
    return {"serve": dict(act=act, expect={"t": t + 1})}


def off(s):
    return {"serve": dict(act=frame(s), expect={"t": s["t"] + 1})}


def naive(s):
    """flat2: every window bets the next echo is healthy (score >= .78, computed by the adapter)."""
    if s["subject"] == "quality":
        return None
    return {"serve": dict(act=frame(s), expect={"t": s["t"] + 1, "healthy": True})}


def bet(s, evolve=True):
    """flat2: exact bet on zero upstream errors, plus `within` for 14 bad echoes in a row."""
    if s["subject"] == "quality":
        if s["healthy"] or not may_ask_capacity(s):
            return None
        return {"recovers": dict(act="watch", expect={"healthy": True}, within=13)}
    expect = {"t": s["t"] + 1}
    if settled(s):
        expect["errors"] = 0
    return {"serve": dict(act=frame(s, evolve), expect=expect)}


def pred(s, evolve=True, at_least=lambda x: {">=": x}):
    """raw2: the same two bets as predicates on the untouched echo (needs the `pred` harness)."""
    e = s["echo"]
    if s["subject"] == "quality":
        if not e or e["score"] >= 0.78 or not may_ask_capacity(s):
            return None
        return {"recovers": dict(act="watch", expect={"echo": {"score": at_least(0.78)}}, within=13)}
    expect = {"t": s["t"] + 1}
    if settled(s) and s["t"] >= 2:
        expect["echo"] = {"errors": 0}
    return {"serve": dict(act=frame(s, evolve), expect=expect)}
