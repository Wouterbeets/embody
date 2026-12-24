"""Own reflex. Folds the log into (last observation, signed gain); feedback-linearised PD.
Probe, not a contender: the bet is the exact next angle, to see whether exact-match can carry a physics prediction."""
import json
import math


def initial():
    return {"gain": None, "last": None}


def learn(k, st):
    last, gain = k["last"], k["gain"]
    if last and last[0] == st["t"] - 1 and abs(last[3]) >= 0.05:
        g = ((st["speed"] - last[2]) / 0.02 - 9.81 * math.sin(last[1])) / last[3]
        if 0.7 <= abs(g) <= 1.3:  # the one kicked tick falls outside and is ignored
            gain = g
    return gain


def update(k, event):
    if event["name"] not in ("embody.step", "embody.wake"):
        return k
    st, bet = event["payload"]["state"], event["payload"]["bet"]
    act = max(-5.0, min(5.0, bet["act"])) if bet else 0.0
    return {"gain": learn(k, st), "last": (st["t"], st["angle"], st["speed"], act)}


def answer(k, args=()):
    st = json.loads(args[0])
    if st["done"]:
        return None
    gain = learn(k, st)
    if gain is None:
        act = 0.5
    else:
        act = (-9.81 * math.sin(st["angle"]) - 100.0 * st["angle"] - 20.0 * st["speed"]) / gain
        if abs(act) < 0.1:  # keep every tick informative about the polarity
            act = 0.1 if act >= 0 else -0.1
        act = max(-5.0, min(5.0, act))
    speed = st["speed"] + 0.02 * (9.81 * math.sin(st["angle"]) + (gain or 1.0) * act)
    return {"balance": {"act": act, "expect": {"angle": round(st["angle"] + 0.02 * speed, 6)}}}
