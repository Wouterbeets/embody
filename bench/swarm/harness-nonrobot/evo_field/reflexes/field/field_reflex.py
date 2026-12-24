"""Reflexes for bench/field. The shared Eyes reads both cues off the public counters."""
KEYS = ("left_ok", "back_ok")


class Eyes:
    """A counter that did not rise means that slot's cue fired. Cue at t-1 predicts shock at t."""
    def __init__(self):
        self.last, self.cue, self.prev, self.t = None, (False, False), (False, False), -1

    def see(self, s):
        if "t" in s and s["t"] == self.t and self.last:
            return self.prev
        now = (False, False)
        if self.last:
            now = tuple(s[k] == self.last[k] for k in KEYS)
        self.prev, self.cue = self.cue, now
        self.last = dict(s)
        self.t = s.get("t", self.t + 1)
        return self.prev


eyes = Eyes()


def act(brace):
    return {"l": 1, "b": 1, "brace": bool(brace)}


def win(s):
    return {"right_ok": s["right_ok"] + 1}


def const(s, fade=None):
    """The published reflex set: always brace versus always cruise."""
    return {k: dict(act=act(b), expect=win(s)) for k, b in (("brace", True), ("cruise", False))}


def rules(s, **extra):
    """Two rules, each trusting one cue."""
    p = eyes.see(s)
    return {k: dict(act=act(p[i]), expect=win(s), **extra) for i, k in enumerate(("left", "back"))}


def ctx(s, epoch=0, phase=0, **extra):
    """Brace/cruise judged separately in each of the four cue contexts; epoch>0 renames ids."""
    l, b = eyes.see(s)
    tag = f"L{l:d}B{b:d}" + (f"e{(eyes.t + phase) // epoch}" if epoch else "")
    return {f"{k}|{tag}": dict(act=act(x), expect=win(s), **extra)
            for k, x in (("cruise", False), ("brace", True))}


def audit(s, epoch=0, phase=0, **extra):
    """Split world. Every rule stakes a watch-only bet on the shock each tick; the act bet reads the
    same ids' scores but is voided, so nothing is counted twice."""
    p = eyes.see(s)
    tag = f"e{(s['t'] + phase) // epoch}" if epoch else ""
    nxt = {"t": s["t"] + 1}
    for i, k in enumerate(("left", "back")):
        if s["subject"] == "rule_" + k:
            return {k + tag: dict(act="watch", expect={**nxt, "shock": p[i]}, **extra)}
    return {k + tag: dict(act=act(p[i]), expect={**nxt, **win(s)}, void=nxt)
            for i, k in enumerate(("left", "back"))}


def side(s, **extra):
    """Composite world. The chosen act also settles what the other rule claimed (needs `also`)."""
    p = eyes.see(s)
    r = s["right_ok"]
    out = {}
    for i, k in enumerate(("left", "back")):
        other = 1 - i
        out[k] = dict(act=act(p[i]), expect=win(s), **extra,
                      also={("left", "back")[other]: {"right_ok": r + int(p[other] == p[i])}})
    return out


ledger = {"loss": [0.0, 0.0], "last": None}


def private(s):
    """Smuggled: a discounted 3:1 loss ledger inside the reflex; hh only sees the chosen act."""
    p, m = eyes.see(s), ledger
    if m["last"]:
        r, brace, guess = m["last"]
        shock = (s["right_ok"] > r) == brace
        for i in (0, 1):
            m["loss"][i] = 0.95 * m["loss"][i] + ((3 if shock else 1) if guess[i] != shock else 0)
    b = p[int(m["loss"][1] < m["loss"][0])]
    m["last"] = (s["right_ok"], b, p)
    return {"private": dict(act=act(b), expect=win(s))}


def trust(s, who=0, need=15, span=20, **extra):
    """Trust one rule; a second subject bets it earns `need` successes within `span` ticks."""
    p = eyes.see(s)
    if s["subject"] == "trust":
        return {"trusted_rule_works": dict(act="watch", within=span,
                                           expect={"right_ok": s["right_ok"] + need}, **extra)}
    nxt = {"t": s["t"] + 1}
    return {"follow": dict(act=act(p[who]), expect=nxt)}
