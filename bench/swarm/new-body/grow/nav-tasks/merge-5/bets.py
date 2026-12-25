"""One owner of the body per tick. Adapts the untouched kernel in embody.py to a 500 Hz robot.

A module proposes: {"id", "tier", "want", "act", "expect", "within"} and may add
    "role"    copied into the settlement record                 "until"/"void"  as in the kernel
    "fail"    a reason: the open bet is a miss, now             "idle": True    never bets, acts only when nobody else does
Order: the highest tier with a proposal owns the body; inside a tier want x trust decides, and a challenger must win by 0.08.
A bet opens once, its command refreshes every tick. A module that stops proposing cancels without blame.
Trust belongs to a motion: give a rewritten motion a new id.
"""
import math

from embody import Loop, holds

MARGIN, MEMORY, BENCH = 0.08, 20, 500


def check(p):
    """The kernel raises on malformed bets, so they are stopped here. Returns a reason or None."""
    if not isinstance(p.get("id"), str) or p.get("act") is None:
        return "needs an id and an action"
    if p.get("idle"):
        return None
    if not isinstance(p.get("expect"), dict) or not p["expect"]:
        return "needs an expectation"
    if type(p.get("within", 1)) is not int or p.get("within", 1) < 1:
        return "bad within"
    if not isinstance(p.get("want", 1.0), (int, float)) or not 0 <= p.get("want", 1.0) <= 1:
        return "bad want"
    if not isinstance(p.get("tier", 0), (int, float)) or not math.isfinite(p.get("tier", 0)):
        return "bad tier"
    return None


class BetLoop:
    def __init__(self, body):
        self.kernel, self.body, self.open, self.count = Loop(), body, None, 0

    # ---- trust
    def trust(self, key):
        kept, missed = self.kernel.score[key]
        return kept / (kept + missed)

    def _forget(self, key):
        """Remember about 20 results, so a repaired motion recovers."""
        s = self.kernel.score[key]
        n = s[0] + s[1] - 2
        if n > MEMORY:
            s[0], s[1] = 1 + (s[0] - 1) * MEMORY / n, 1 + (s[1] - 1) * MEMORY / n

    def record(self):
        return {"count": self.count, "score": {k: [round(v, 3) for v in s] for k, s in self.kernel.score.items() if s != [1, 1]}}

    def restore(self, saved, tail=()):
        """`tail`: settled results from the log. Each has a number, so none is counted twice."""
        self.count = int(saved.get("count", 0))
        for k, (a, b) in saved.get("score", {}).items():
            self.kernel.score[k] = [a, b]
        for r in tail:
            if r.get("n", 0) > self.count and r.get("outcome") in ("kept", "missed"):
                self.kernel.score[r["id"]][r["outcome"] == "missed"] += 1
                self._forget(r["id"])
            self.count = max(self.count, r.get("n", 0))

    # ---- settling
    def _close(self, outcome, why=""):
        bet, self.open = self.open, None
        self.kernel.pending.pop("body", None)
        self.count += 1
        if outcome != "cancelled":
            self._forget(bet["id"])
        out = {"n": self.count, "id": bet["id"], "outcome": outcome, "kept": outcome == "kept", "ticks": bet["age"], "role": bet.get("role", "")}
        if why:
            out["why"] = why
        return out

    def _settle(self, facts, mine):
        bet = self.open
        if mine is None:
            return self._close("cancelled", "withdrawn")
        if mine.get("fail"):
            self.kernel.score[bet["id"]][1] += 1
            return self._close("missed", str(mine["fail"]))
        bet["age"] += 1
        r = self.kernel.observe("body", facts)
        if r:
            return self._close("kept" if r["kept"] else "missed", "" if r["kept"] else "time")
        if "body" not in self.kernel.pending:
            return self._close("cancelled", "void")
        return None

    def tick(self, state, propose):
        """-> {"result": [settlements], "bet": {"id", "act"} or None, "opened": bool}"""
        proposals = propose(state) or []
        facts, results, opened = self.body.facts, [], False
        table = {p["id"]: p for p in proposals if not p.get("idle")}
        if self.open and self.body.frozen:                 # telemetry fault: neither time nor blame passes
            mine = table.get(self.open["id"])
            return {"result": [], "bet": {"id": self.open["id"], "act": self.body.damp()}, "opened": False}
        if self.open:
            r = self._settle(facts, table.get(self.open["id"]))
            if r:
                results.append(r)
                self.body.settled(r)
                table.pop(r["id"], None)                    # it must see its own result before it proposes again
        live = {k: p for k, p in table.items() if not p.get("fail")}
        if live:
            top = max(p.get("tier", 0) for p in live.values())
            if self.open is None or top > self.open["tier"]:
                rivals = {k: p for k, p in live.items() if p.get("tier", 0) == top}
            elif top == self.open["tier"]:
                bar = self.open["want"] * self.trust(self.open["id"]) + MARGIN
                rivals = {k: p for k, p in live.items() if p.get("tier", 0) == top and k != self.open["id"] and p.get("want", 1.0) * self.trust(k) > bar}
            else:
                rivals = {}
            win = self.kernel.choose(facts, rivals) if rivals else None
            if win:
                if self.open:
                    results.append(self._close("cancelled", "outranked by " + win["id"]))
                    self.body.settled(results[-1])
                self.open = {k: win.get(k) for k in ("id", "tier", "want", "role")}
                self.open.update(tier=win.get("tier", 0), want=win.get("want", 1.0), role=win.get("role", ""), age=0)
                self.kernel.pending["body"] = {k: win[k] for k in ("id", "expect", "within", "until", "void") if k in win}
                opened = True
        if self.open:
            mine = table.get(self.open["id"])
            act = mine["act"] if mine else None
            bet = {"id": self.open["id"], "act": act}
        else:
            idle = [p for p in proposals if p.get("idle")]
            best = max(idle, key=lambda p: p.get("tier", 0), default=None)
            bet = {"id": best["id"], "act": best["act"]} if best else None
        if bet and callable(bet["act"]):
            bet["act"] = self.body.run(bet["id"], bet["act"])
        if bet and bet["act"] is None:
            bet["act"] = self.body.damp()
        return {"result": results, "bet": bet, "opened": opened}
