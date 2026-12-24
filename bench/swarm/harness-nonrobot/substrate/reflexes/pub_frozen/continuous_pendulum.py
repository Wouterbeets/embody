import json
import math

DT = 0.02
G = 9.81
U_MAX = 5.0
KP = 100.0
KD = 20.0
PROBE_ACT = 0.5
MIN_U = 0.05
ERR_TOL = 0.05


def _clamp(x, lo, hi):
    if x < lo:
        return lo
    if x > hi:
        return hi
    return x


def _refine(knowledge, t, angle, speed):
    pg = knowledge["pg"]
    suspect = knowledge["suspect"]
    last = knowledge["last"]
    if last is None:
        return pg, suspect
    tp, ap, sp, actp = last
    if t != tp + 1 or actp is None:
        return pg, suspect
    up = _clamp(actp, -U_MAX, U_MAX)
    a_ctrl = (speed - sp) / DT - G * math.sin(ap)
    if pg is None or suspect:
        if abs(up) >= MIN_U:
            cand = a_ctrl / up
            if 0.2 <= abs(cand) <= 5.0:
                return cand, False
        return pg, suspect
    err_same = abs(a_ctrl - pg * up)
    if err_same > ERR_TOL:
        err_flip = abs(a_ctrl - (-pg) * up)
        if err_flip < ERR_TOL and abs(up) >= MIN_U:
            cand = a_ctrl / up
            if 0.2 <= abs(cand) <= 5.0:
                return cand, False
        return -pg, True
    return pg, suspect


def initial():
    return {"pg": None, "suspect": False, "last": None}


def update(knowledge, event):
    if event.get("name") not in ("embody.step", "embody.wake"):
        return knowledge
    payload = event.get("payload")
    if not isinstance(payload, dict):
        return knowledge
    state = payload.get("state")
    if not isinstance(state, dict) or state.get("subject") != "pendulum":
        return knowledge
    t = state["t"]
    angle = state["angle"]
    speed = state["speed"]
    bet = payload.get("bet")
    act = bet.get("act") if isinstance(bet, dict) else None
    pg, suspect = _refine(knowledge, t, angle, speed)
    return {"pg": pg, "suspect": suspect, "last": (t, angle, speed, act)}


def answer(knowledge, args=()):
    state = json.loads(args[0])
    if state.get("done"):
        return None
    t = state["t"]
    angle = state["angle"]
    speed = state["speed"]
    pg, suspect = _refine(knowledge, t, angle, speed)
    if pg is None:
        act = PROBE_ACT
    else:
        a_des = -KP * angle - KD * speed - G * math.sin(angle)
        act = a_des / pg
        if suspect and abs(act) < 0.2:
            act = 0.2 if act >= 0.0 else -0.2
        act = _clamp(act, -U_MAX, U_MAX)
    return {
        "ctrl": {
            "act": float(act),
            "expect": {"t": t + 1},
            "within": 1,
            "want": 1.0,
        }
    }
