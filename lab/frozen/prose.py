import json

ACTS = ("a", "b", "c", "d")
STEP_NAMES = ("embody.step", "embody.wake")
RES_CAP = 400


def initial():
    return {"own": {}, "test": {}}


def _act_from_id(v):
    if isinstance(v, str) and ":" in v:
        tail = v.rsplit(":", 1)[1]
        if tail in ACTS:
            return tail
    return None


def _act_of(bet, depth=0):
    if not isinstance(bet, dict) or depth > 3:
        return None
    a = bet.get("act")
    if isinstance(a, str) and a in ACTS:
        return a
    if isinstance(a, dict):
        v = a.get("a")
        if isinstance(v, str) and v in ACTS:
            return v
    acts = bet.get("acts")
    if isinstance(acts, list):
        for it in acts:
            if isinstance(it, str) and it in ACTS:
                return it
            if isinstance(it, dict):
                v = it.get("a", it.get("act"))
                if isinstance(v, str) and v in ACTS:
                    return v
    for k in ("strategy", "strategy_id", "sid", "id", "name"):
        r = _act_from_id(bet.get(k))
        if r:
            return r
    for k, v in bet.items():
        if isinstance(v, dict):
            r = _act_of(v, depth + 1)
            if r:
                return r
            r = _act_from_id(k)
            if r:
                return r
    return None


def _new_dev():
    return {"obs": [], "res": []}


def _push(dev, x, act):
    dev["obs"].append([x, act])
    if len(dev["obs"]) > 3:
        dev["obs"] = dev["obs"][-3:]
    o = dev["obs"]
    if len(o) == 3 and o[0][1] in ACTS:
        try:
            d = int(o[2][0]) - int(o[1][0])
        except Exception:
            d = None
        if d is not None:
            dev["res"].append([o[0][1], d])
            if len(dev["res"]) > RES_CAP:
                dev["res"] = dev["res"][-RES_CAP:]


def _step_fields(ev):
    if not isinstance(ev, dict):
        return None
    if ev.get("name") not in STEP_NAMES:
        return None
    p = ev.get("payload")
    if not isinstance(p, dict):
        return None
    st = p.get("state")
    if not isinstance(st, dict):
        return None
    subj = st.get("subject")
    x = st.get("x")
    if not isinstance(subj, str) or isinstance(x, bool) or not isinstance(x, (int, float)):
        return None
    return subj, x, _act_of(p.get("bet"))


def _feasible(cons):
    vals = list(cons.values())
    return vals.count(1) <= 1 and vals.count(-1) <= 1 and vals.count(0) <= 2


def _constraints(res):
    cons = {}
    for act, d in reversed(res):
        if d not in (-1, 0, 1) or act not in ACTS:
            continue
        if act in cons:
            if cons[act] != d:
                break
            continue
        t = dict(cons)
        t[act] = d
        if not _feasible(t):
            break
        cons = t
    return cons


def update(memory, event):
    if not isinstance(memory, dict):
        memory = initial()
    memory.setdefault("own", {})
    memory.setdefault("test", {})
    if not isinstance(event, dict):
        return memory
    name = event.get("name")
    if name in STEP_NAMES:
        f = _step_fields(event)
        if f:
            subj, x, act = f
            dev = memory["own"].setdefault(subj, _new_dev())
            _push(dev, x, act)
        return memory
    if name == "account.received":
        p = event.get("payload")
        rec = p.get("record") if isinstance(p, dict) else None
        if not isinstance(rec, list):
            return memory
        devs = {}
        for ev in rec:
            f = _step_fields(ev)
            if not f:
                continue
            subj, x, act = f
            _push(devs.setdefault(subj, _new_dev()), x, act)
        for subj, dev in devs.items():
            cons = _constraints(dev["res"])
            if cons:
                memory["test"][subj] = cons
        return memory
    return memory


def _choose(cons, test):
    if test:
        for a, v in test.items():
            if a in cons and cons[a] != v:
                test = None
                break
    if test and not _feasible(dict(list(test.items()) + list(cons.items()))):
        test = None
    total = 0.0
    pplus = {a: 0.0 for a in ACTS}
    pminus = {a: 0.0 for a in ACTS}
    for p in ACTS:
        for m in ACTS:
            if m == p:
                continue
            val = {a: (1 if a == p else (-1 if a == m else 0)) for a in ACTS}
            if any(val[a] != v for a, v in cons.items()):
                continue
            w = 1.0
            if test:
                for a, v in test.items():
                    if a in val and val[a] == v:
                        w *= 4.0
            total += w
            pplus[p] += w
            pminus[m] += w
    if total <= 0:
        return None
    for a in ACTS:
        pplus[a] /= total
        pminus[a] /= total
    for a in ACTS:
        if pplus[a] >= 0.999999:
            return a
    cands = [a for a in ACTS if pplus[a] > 1e-9]
    if not cands:
        return None
    cands.sort(key=lambda a: (-(pplus[a] - pminus[a]), -pplus[a], a))
    return cands[0]


def answer(memory, args):
    raw = args[0] if isinstance(args, (tuple, list)) and args else args
    try:
        obs = json.loads(raw) if isinstance(raw, (str, bytes)) else raw
    except Exception:
        return None
    if not isinstance(obs, dict):
        return None
    if obs.get("done"):
        return None
    subj = obs.get("subject")
    x = obs.get("x")
    if not isinstance(subj, str) or isinstance(x, bool) or not isinstance(x, (int, float)):
        return None
    memory = memory if isinstance(memory, dict) else initial()
    dev = (memory.get("own") or {}).get(subj) or _new_dev()
    o = list(dev.get("obs") or [])
    if o and o[-1][1] in ACTS:
        return None
    res = list(dev.get("res") or [])
    tmp = o + [[x, None]]
    if len(tmp) >= 3 and tmp[-3][1] in ACTS:
        try:
            res.append([tmp[-3][1], int(tmp[-1][0]) - int(tmp[-2][0])])
        except Exception:
            pass
    cons = _constraints(res)
    test = (memory.get("test") or {}).get(subj)
    test = dict(test) if isinstance(test, dict) else None
    act = _choose(cons, test)
    if act is None:
        return None
    return {
        subj + ":" + act: {
            "act": act,
            "expect": {"x": x + 1},
            "within": 2,
            "want": 1.0,
        }
    }
