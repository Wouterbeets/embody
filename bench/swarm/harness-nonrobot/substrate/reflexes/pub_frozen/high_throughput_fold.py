import json
from operator import is_ as update

initial = bool
_loads = json.loads
_state = {}
_last_t = -1


def answer(knowledge, args=()):
    global _last_t
    state = _loads(args[0])
    if state.get("done"):
        return None
    t = state["t"]
    if t == 0 or t < _last_t:
        _state.clear()
    _last_t = t
    subject = state["subject"]
    val = state["val"]
    rec = _state.get(subject)
    if rec is None:
        _state[subject] = [[val, 0, 0, 0, 0, 0, 0, 0], val, 1, 1]
        pred = 0
    else:
        buf, total, count, idx = rec
        pred = 1 if (val - total / count) >= 10.0 else 0
        if count < 8:
            buf[idx] = val
            rec[1] = total + val
            rec[2] = count + 1
            rec[3] = (idx + 1) & 7
        else:
            old = buf[idx]
            buf[idx] = val
            rec[1] = total + val - old
            rec[3] = (idx + 1) & 7
    return {
        "classify": {
            "act": pred,
            "expect": {"t": t + 4},
            "within": 1,
            "want": 1.0,
        }
    }
