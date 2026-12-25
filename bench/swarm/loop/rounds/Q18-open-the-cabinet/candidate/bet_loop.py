"""Robotics adapter around the immutable embody.Loop.

embody.Loop still owns pending bets, settlement and trust. This layer turns rich
500 Hz proposals into the one-boolean bets it understands, and adds what a body needs:
tiers, channels, symmetric preemption, streaming actions and bounded trust.

Proposal: {act, expect, within, want} plus optional
  fail      predicates that settle the bet as a miss at once (e.g. a fall mid-reach)
  maintain  expect must hold on every tick of `within`
  tier      higher tiers win outright; within a tier, want * trust decides
  role      'idle' proposals never bet: they are the default action when nothing else wants the body
  owns      channel name (default 'body'); only the body channel reaches the motors
Predicates map a dot path to a value or to {op: value}; delta_ge / delta_le are relative to bet open.
"""
from __future__ import annotations

from embody import Loop

MARGIN = 0.08       # a challenger must beat the incumbent by this much expected value
TRUST_WINDOW = 20   # settled bets remembered per skill, so repaired skills recover
MISSING = object()

_OPS = {
    ">=": lambda a, b: a >= b, ">": lambda a, b: a > b, "<=": lambda a, b: a <= b, "<": lambda a, b: a < b,
    "==": lambda a, b: a == b, "!=": lambda a, b: a != b, "in": lambda a, b: a in b,
}


def lookup(state, path):
    for key in path.split("."):
        if isinstance(state, dict):
            state = state.get(key, MISSING)
        elif isinstance(state, (list, tuple)) and key.isdigit() and int(key) < len(state):
            state = state[int(key)]
        else:
            return MISSING
        if state is MISSING:
            return MISSING
    return state


def met(state, path, want, base):
    """One predicate. Missing data never satisfies anything."""
    have = lookup(state, path)
    if have is MISSING or have is None:
        return False
    if not isinstance(want, dict):
        return type(have) is type(want) and have == want
    for op, x in want.items():
        if op in ("delta_ge", "delta_le"):
            if base.get(path) is None:
                return False
            diff = have - base[path]
            if not (diff >= x if op == "delta_ge" else diff <= x):
                return False
        elif not _OPS[op](have, x):
            return False
    return True


def every(state, preds, base):
    return all(met(state, k, v, base) for k, v in preds.items())


def anchors(state, preds):
    out = {}
    for path, want in preds.items():
        if isinstance(want, dict) and ("delta_ge" in want or "delta_le" in want):
            have = lookup(state, path)
            out[path] = None if have is MISSING else have
    return out


class BetLoop:
    def __init__(self):
        self.core = Loop()
        self.open = {}      # channel -> the live proposal behind the core's pending bet

    # -- trust ---------------------------------------------------------------
    def trust(self, key):
        kept, missed = self.core.score[key] if key in self.core.score else (1, 1)
        return kept / (kept + missed)

    def _bound(self, key):
        s = self.core.score[key]
        total = s[0] + s[1]
        if total > TRUST_WINDOW:
            s[:] = [max(1.0, x * TRUST_WINDOW / total) for x in s]

    def snapshot(self):
        return {"score": {k: list(v) for k, v in self.core.score.items()}}

    def restore(self, snap):
        for k, v in (snap.get("score") or {}).items():
            if len(v) == 2 and min(v) > 0:
                self.core.score[k] = [v[0], v[1]]

    def credit(self, result):
        """Replay one logged embody.result (settled after the last checkpoint)."""
        self.core.score[result["id"]][0 if result["kept"] else 1] += 1
        self._bound(result["id"])

    # -- settling ------------------------------------------------------------
    def _settle(self, ch, state):
        bet = self.open[ch]
        now = every(state, bet["expect"], bet["base"])
        failed = bool(bet["fail"]) and any(met(state, k, v, bet["base"]) for k, v in bet["fail"].items())
        if bet["maintain"]:
            last = self.core.pending[ch]["within"] <= 1
            ok, end = now and last and not failed, failed or not now
        else:
            ok, end = now and not failed, failed
        result = self.core.observe(ch, {"ok": ok, "end": end})
        if result is None:
            return None
        del self.open[ch]
        self._bound(bet["id"])
        return {"id": bet["id"], "kept": result["kept"], "role": bet["role"], "owns": ch,
                "failed": failed, "expect": bet["expect"]}

    def void(self, ch="body"):
        """Cancel without credit or blame."""
        if ch in self.open:
            self.core.observe(ch, {"void": True})
            del self.open[ch]

    # -- choosing ------------------------------------------------------------
    def _best(self, state, group):
        """Highest tier with a live candidate; inside it, the core's own want * trust rule."""
        for tier in sorted({p.get("tier", 1) for p in group.values()}, reverse=True):
            cands = {}
            for key, p in group.items():
                if p.get("tier", 1) != tier:
                    continue
                if not isinstance(p.get("expect"), dict) or not p["expect"]:
                    raise ValueError(f"{key}: need a nonempty expectation")
                done = not p.get("maintain") and every(state, p["expect"], anchors(state, p["expect"]))
                cands[key] = {"act": p.get("act"), "expect": {"ok": True}, "within": p.get("within", 1),
                              "want": p.get("want", 1), "until": {"end": True}, "void": {"void": True}}
                if done:
                    del cands[key]
            win = self.core.choose({}, cands) if cands else None
            if win:
                return win, tier
        return None, None

    def _value(self, key, p):
        return p.get("want", 1) * self.trust(key)

    def tick(self, state, propose):
        results = [r for ch in list(self.open) if (r := self._settle(ch, state))]
        proposals = propose(state)
        if proposals is None:
            for ch in list(self.open):
                self.void(ch)
            return {"state": state, "result": results or None, "bet": None, "wake": self._wake(results, True)}
        groups, idle = {}, None
        for key, p in proposals.items():
            if p.get("role") == "idle":
                if idle is None or p.get("want", 0) > idle[1].get("want", 0):
                    idle = (key, p)
            else:
                groups.setdefault(p.get("owns", "body"), {})[key] = p
        for ch in list(self.open):
            if self.open[ch]["id"] not in groups.get(ch, {}):
                self.void(ch)       # its rung withdrew
        for ch, group in groups.items():
            win, tier = self._best(state, group)
            held = self.open.get(ch)
            if held and win and win["id"] != held["id"]:
                mine = group[held["id"]]
                my_tier = mine.get("tier", 1)
                if tier > my_tier or (tier == my_tier and self._value(win["id"], group[win["id"]])
                                      > self._value(held["id"], mine) + MARGIN):
                    self.void(ch)
                    held = None
            if held is None and win:
                p = group[win["id"]]
                self.core.pending[ch] = win
                self.open[ch] = {"id": win["id"], "expect": p["expect"], "fail": p.get("fail") or {},
                                 "maintain": bool(p.get("maintain")), "role": p.get("role", "attempt"),
                                 "base": anchors(state, {**p["expect"], **(p.get("fail") or {})})}
        bet = None
        live = self.open.get("body")
        if live:
            p = groups["body"][live["id"]]      # the action streams; the bet stays put
            bet = {"id": live["id"], "act": p["act"], "expect": live["expect"],
                   "within": self.core.pending["body"]["within"], "role": live["role"]}
        elif idle:
            bet = {"id": idle[0], "act": idle[1]["act"], "expect": {}, "within": 1, "role": "idle"}
        return {"state": state, "result": results or None, "bet": bet, "wake": self._wake(results, bet is not None)}

    @staticmethod
    def _wake(results, busy):
        if any(not r["kept"] for r in results):
            return "miss"
        return None if busy else "empty"
