import copy
import json

ACTS = ("a", "b", "c", "d")
RANK = {1: 0, None: 1, 0: 2, -1: 3}
WORDS = {
    "+1": 1, "1": 1, "-1": -1, "0": 0,
    "advance": 1, "advances": 1, "forward": 1, "up": 1, "plus": 1, "good": 1,
    "backfire": -1, "backfires": -1, "back": -1, "down": -1, "minus": -1, "bad": -1,
    "noop": 0, "no-op": 0, "no_op": 0, "none": 0, "nothing": 0, "neutral": 0,
}


def _new():
    return {"x": None, "pend": None, "own": {}, "seen": {}, "clock": 0, "dprior": {}, "tprior": {}}


def initial():
    return {"subj": {}}


def _dev(mem, s):
    d = mem["subj"].get(s)
    if d is None:
        d = _new()
        mem["subj"][s] = d
    return d


def _is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _state(h):
    if not h:
        return None
    strong = None
    zeros = 0
    for v in h:
        if v != 0:
            strong = v
            zeros = 0
        else:
            zeros += 1
    if strong is None:
        return 0
    return 0 if zeros >= 2 else strong


def _prior(d, a):
    if a in d["dprior"]:
        return d["dprior"][a]
    return d["tprior"].get(a)


def _demote(d, keep=None):
    for a in list(d["own"]):
        if a == keep:
            continue
        st = _state(d["own"][a])
        if st is not None:
            d["dprior"][a] = st
        del d["own"][a]


def _record(d, a, dx):
    if a not in ACTS:
        return
    h = list(d["own"].get(a, []))
    before = _state(h)
    weak = len(h) == 1 and h[0] == 0
    h.append(dx)
    after = _state(h)
    d["own"][a] = h
    d["clock"] += 1
    d["seen"][a] = d["clock"]
    drift = before is not None and after != before and not weak
    if not drift:
        sts = [_state(v) for v in d["own"].values()]
        drift = sts.count(1) > 1 or sts.count(-1) > 1
    if drift:
        _demote(d, a)
        d["own"][a] = [dx]


def _observe(d, st, bet):
    x = st.get("x")
    if not _is_int(x):
        return
    p = d["pend"]
    if p is not None:
        p["n"] += 1
        dx = x - p["x0"]
        if p["n"] >= 2 or dx != 0:
            d["pend"] = None
            if dx in (-1, 0, 1):
                _record(d, p["act"], dx)
            else:
                _demote(d)
    elif d["x"] is not None and x != d["x"]:
        _demote(d)
    d["x"] = x
    if st.get("done"):
        _demote(d)
        d["pend"] = None
        d["x"] = None
        return
    if isinstance(bet, dict):
        a = bet.get("act")
        if a in ACTS:
            d["pend"] = {"act": a, "x0": x, "n": 0}


def _step(mem, payload):
    if not isinstance(payload, dict):
        return
    st = payload.get("state")
    if not isinstance(st, dict):
        return
    s = st.get("subject")
    if not isinstance(s, str):
        return
    _observe(_dev(mem, s), st, payload.get("bet"))


def _norm(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)) and v in (-1, 0, 1):
        return int(v)
    if isinstance(v, str):
        return WORDS.get(v.strip().lower())
    return None


def _scan(obj, tmp, claims, depth):
    if depth > 60:
        return
    if isinstance(obj, list):
        for it in obj:
            _scan(it, tmp, claims, depth + 1)
        return
    if not isinstance(obj, dict):
        return
    nm = obj.get("name")
    if nm in ("embody.step", "embody.wake") and isinstance(obj.get("payload"), dict):
        _step(tmp, obj["payload"])
        return
    st = obj.get("state")
    if isinstance(st, dict) and "bet" in obj and isinstance(st.get("subject"), str):
        _step(tmp, obj)
        return
    s = obj.get("subject", obj.get("device"))
    if isinstance(s, str):
        a = obj.get("act", obj.get("actuator", obj.get("action")))
        if a in ACTS:
            for key in ("delta", "effect", "dx", "sign", "value"):
                if key in obj:
                    v = _norm(obj[key])
                    if v is not None:
                        claims.append((s, a, v))
                    break
        for key in ("plus", "advance", "up", "good", "best"):
            if obj.get(key) in ACTS:
                claims.append((s, obj[key], 1))
        for key in ("minus", "backfire", "down", "bad", "worst"):
            if obj.get(key) in ACTS:
                claims.append((s, obj[key], -1))
    for k, v in obj.items():
        if isinstance(k, str) and k not in ACTS and isinstance(v, dict) and v and all(kk in ACTS for kk in v):
            for kk, vv in v.items():
                n = _norm(vv)
                if n is not None:
                    claims.append((k, kk, n))
    for v in obj.values():
        if isinstance(v, (dict, list)):
            _scan(v, tmp, claims, depth + 1)


def _testimony(mem, obj):
    tmp = {"subj": {}}
    claims = []
    _scan(obj, tmp, claims, 0)
    for s, d in tmp["subj"].items():
        for a, v in d["dprior"].items():
            claims.append((s, a, v))
        for a, h in d["own"].items():
            v = _state(h)
            if v is not None:
                claims.append((s, a, v))
    for s, a, v in claims:
        if isinstance(s, str) and a in ACTS and v in (-1, 0, 1):
            _dev(mem, s)["tprior"][a] = v


def update(memory, event):
    try:
        if not isinstance(memory, dict) or "subj" not in memory:
            memory = initial()
        if not isinstance(event, dict):
            return memory
        name = event.get("name", "")
        payload = event.get("payload")
        if name in ("embody.step", "embody.wake") and event.get("via") != "account":
            _step(memory, payload)
        elif isinstance(payload, (dict, list)):
            _testimony(memory, payload)
    except Exception:
        pass
    return memory


def _choose(d):
    own = d["own"]
    states = {a: _state(h) for a, h in own.items() if a in ACTS}
    plus = [a for a in ACTS if states.get(a) == 1]
    if plus:
        plus.sort(key=lambda a: -d["seen"].get(a, 0))
        return plus[0], 1.0
    untested = [a for a in ACTS if a not in states]
    if untested:
        swap = any(_prior(d, k) == 1 and v == -1 for k, v in states.items())
        neg_found = any(v == -1 for v in states.values())

        def key(a):
            p = _prior(d, a)
            r = RANK.get(p, 1)
            if p == -1 and swap:
                r = -1
            elif p == -1 and neg_found:
                r = 1
            return (r, ACTS.index(a))

        untested.sort(key=key)
        return untested[0], 0.5
    pool = [a for a in ACTS if states.get(a) == 0]
    if not pool:
        pool = [a for a in ACTS if states.get(a) != -1] or list(ACTS)
    pool.sort(key=lambda a: (d["seen"].get(a, 0), ACTS.index(a)))
    return pool[0], 0.3


def answer(memory, args):
    raw = args[0] if args else None
    try:
        st = json.loads(raw) if isinstance(raw, str) else raw
    except Exception:
        return {}
    if not isinstance(st, dict):
        return {}
    if st.get("done"):
        return None
    s = st.get("subject")
    x = st.get("x")
    if not isinstance(s, str) or not _is_int(x):
        return {}
    subj = memory.get("subj", {}) if isinstance(memory, dict) else {}
    d = copy.deepcopy(subj.get(s)) if isinstance(subj.get(s), dict) else _new()
    _observe(d, st, None)
    if d["pend"] is not None:
        return {}
    a, w = _choose(d)
    return {s + "." + a: {"act": a, "expect": {"x": x + 1}, "within": 2, "want": w}}
