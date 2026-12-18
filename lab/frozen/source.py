import copy
import json

ACTS = ["a", "b", "c", "d"]
STEP_NAMES = ("embody.step", "embody.wake")


def initial():
    return {"own": {}, "old": {}, "hint": {}, "pend": {}, "tpend": {}}


def _int(v):
    return v if type(v) is int else None


def _act(v, depth=0):
    if depth > 3:
        return None
    if isinstance(v, str):
        return v if v in ACTS else None
    if isinstance(v, dict):
        for k in ("a", "act", "actuator", "action"):
            if k in v:
                r = _act(v[k], depth + 1)
                if r:
                    return r
        for val in v.values():
            r = _act(val, depth + 1)
            if r:
                return r
    if isinstance(v, list):
        for val in v:
            r = _act(val, depth + 1)
            if r:
                return r
    return None


def _record(mem, s, a, d):
    cur = mem["own"].setdefault(s, {})
    old = mem["old"].setdefault(s, {})
    contra = a in cur and cur[a] != d
    if not contra:
        trial = dict(cur)
        trial[a] = d
        vals = list(trial.values())
        if vals.count(1) > 1 or vals.count(-1) > 1 or vals.count(0) > 2:
            contra = True
    if contra:
        old.update(cur)
        mem["own"][s] = {a: d}
    else:
        cur[a] = d


def _hint(mem, s, a, d):
    mem["hint"].setdefault(s, {})[a] = d


def _pair(pend, payload, rec):
    if not isinstance(payload, dict):
        return
    st = payload.get("state")
    if not isinstance(st, dict):
        return
    s = st.get("subject")
    x = _int(st.get("x"))
    if not isinstance(s, str):
        return
    p = pend.get(s)
    if p is not None and payload.get("result") is not None:
        pend.pop(s, None)
        if x is not None:
            d = x - p["x0"]
            if d in (-1, 0, 1):
                rec(s, p["a"], d)
    bet = payload.get("bet")
    if isinstance(bet, dict) and x is not None:
        a = _act(bet.get("act"))
        if a:
            pend[s] = {"a": a, "x0": x}


def _walk(mem, node, depth=0):
    if depth > 12:
        return
    if isinstance(node, list):
        for item in node:
            _walk(mem, item, depth + 1)
        return
    if not isinstance(node, dict):
        return
    if node.get("name") in STEP_NAMES and isinstance(node.get("payload"), dict):
        _pair(mem["tpend"], node["payload"], lambda s, a, d: _hint(mem, s, a, d))
        return
    s = node.get("subject", node.get("device"))
    a = None
    for k in ("act", "actuator", "action", "a"):
        if k in node:
            a = _act(node[k])
            if a:
                break
    eff = None
    for k in ("effect", "delta", "value", "dx"):
        if k in node and _int(node[k]) in (-1, 0, 1):
            eff = node[k]
            break
    if isinstance(s, str) and a and eff is not None:
        _hint(mem, s, a, eff)
    for val in node.values():
        if isinstance(val, (dict, list)):
            _walk(mem, val, depth + 1)


def update(memory, event):
    try:
        if not isinstance(event, dict):
            return memory
        name = event.get("name")
        payload = event.get("payload")
        if name in STEP_NAMES and event.get("via") != "account":
            _pair(memory["pend"], payload, lambda s, a, d: _record(memory, s, a, d))
        elif isinstance(payload, (dict, list)):
            if name == "account.received" or event.get("via") == "account" or not str(name).startswith(("view.", "command.", "intent.")):
                _walk(memory, payload)
    except Exception:
        pass
    return memory


def _choose(mem, s):
    cur = mem["own"].get(s, {})
    for a in ACTS:
        if cur.get(a) == 1:
            return a
    candidates = [a for a in ACTS if a not in cur]
    if not candidates:
        return None
    old = mem["old"].get(s, {})
    hint = mem["hint"].get(s, {})

    def rank(a):
        h = old.get(a, hint.get(a))
        return ({1: 0, 0: 1, -1: 2}.get(h, 1), ACTS.index(a))

    candidates.sort(key=rank)
    return candidates[0]


def answer(memory, args):
    try:
        raw = args[0] if args else None
        obs = raw if isinstance(raw, dict) else json.loads(raw)
    except Exception:
        return None
    if not isinstance(obs, dict) or obs.get("done"):
        return None
    s = obs.get("subject")
    x = _int(obs.get("x"))
    if not isinstance(s, str) or x is None:
        return None
    mem = copy.deepcopy(memory)
    p = mem["pend"].pop(s, None)
    if p is not None:
        d = x - p["x0"]
        if d in (-1, 0, 1):
            _record(mem, s, p["a"], d)
    a = _choose(mem, s)
    if a is None:
        mem["old"].setdefault(s, {}).update(mem["own"].get(s, {}))
        mem["own"][s] = {}
        a = _choose(mem, s)
    if a is None:
        return None
    return {f"{s}.{a}": {"act": a, "expect": {"x": x + 1}, "within": 2, "want": 1.0}}
