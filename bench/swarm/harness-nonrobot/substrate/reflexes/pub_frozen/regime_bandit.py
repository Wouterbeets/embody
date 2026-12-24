import json
import math

ARMS = (0, 1, 2, 3)
SHIFT_1 = 60
SHIFT_2 = 120
P_OPT = 0.95
P_OTHER = 0.05
LOG_ODDS = math.log(P_OPT / P_OTHER)


def _build_model(w_perm=0.99, w_a2a0=0.0099, w_consec=0.0001):
    model = []
    for a in ARMS:
        for b in ARMS:
            for c in ARMS:
                if a != b and b != c and a != c:
                    w = w_perm / 24.0
                elif a != b and b != c and a == c:
                    w = w_a2a0 / 12.0
                else:
                    w = w_consec / 28.0
                model.append((a, 4 + b, 8 + c, math.log(w)))
    return tuple(model)


MODEL = _build_model()
EMPTY = (0,) * 12


def _phase(t):
    if t < SHIFT_1:
        return 0
    if t < SHIFT_2:
        return 1
    return 2


def _record(knowledge, state):
    arm = state.get("last_arm")
    if type(arm) is not int or arm not in ARMS:
        return knowledge
    t = state.get("t")
    if type(t) is not int or t < 1:
        return knowledge
    idx = _phase(t - 1) * 4 + arm
    delta = 1 if state.get("last_ok") else -1
    out = list(knowledge)
    out[idx] += delta
    return tuple(out)


def initial():
    return EMPTY


def update(knowledge, event):
    if event.get("name") not in ("embody.step", "embody.wake"):
        return knowledge
    payload = event.get("payload")
    if not isinstance(payload, dict):
        return knowledge
    state = payload.get("state")
    if not isinstance(state, dict):
        return knowledge
    return _record(knowledge, state)


def answer(knowledge, args=()):
    state = json.loads(args[0])
    if state.get("done"):
        return None
    stats = _record(knowledge, state)
    t = state.get("t", 0)
    cur_phase = _phase(t if type(t) is int else 0)
    offset = cur_phase * 4

    log_weights = [
        lp + (stats[i0] + stats[i1] + stats[i2]) * LOG_ODDS
        for i0, i1, i2, lp in MODEL
    ]
    max_lw = max(log_weights)
    m0 = m1 = m2 = m3 = 0.0
    for (i0, i1, i2, _), lw in zip(MODEL, log_weights):
        w = math.exp(lw - max_lw)
        arm = (i0 if cur_phase == 0 else (i1 if cur_phase == 1 else i2)) - offset
        if arm == 0:
            m0 += w
        elif arm == 1:
            m1 += w
        elif arm == 2:
            m2 += w
        else:
            m3 += w

    best_arm, best_val = 0, m0
    if m1 > best_val:
        best_arm, best_val = 1, m1
    if m2 > best_val:
        best_arm, best_val = 2, m2
    if m3 > best_val:
        best_arm, best_val = 3, m3

    return {
        f"arm_{best_arm}": {
            "act": best_arm,
            "expect": {"streak": state["streak"] + 1},
            "within": 1,
            "want": 1.0,
        }
    }
