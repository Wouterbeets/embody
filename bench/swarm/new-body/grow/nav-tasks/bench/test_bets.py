"""python -m pytest test_bets.py   with the body on PYTHONPATH"""
import json, types
import bets


class Fake:
    def __init__(self): self.facts, self.frozen, self.seen = {}, False, []
    def run(self, key, act): return act(None)
    def damp(self): return "damp"
    def settled(self, r): self.seen.append(r)


def P(i, tier=1, want=1.0, **k): return {"id": i, "tier": tier, "want": want, "act": i, "expect": {"ok": True}, "within": 5, **k}


def loop(): f = Fake(); return bets.BetLoop(f), f


def test_kept_and_missed_move_trust():
    l, f = loop(); f.facts = {"ok": False}
    l.tick({}, lambda s: [P("a")]); f.facts = {"ok": True}
    r = l.tick({}, lambda s: [P("a")])["result"]
    assert r[0]["outcome"] == "kept" and l.trust("a") == 2 / 3
    f.facts = {"ok": False}
    for _ in range(6): out = l.tick({}, lambda s: [P("b")])
    assert out["result"][0]["outcome"] == "missed" and l.trust("b") == 1 / 3


def test_higher_tier_takes_the_body_without_blame():
    l, f = loop(); l.tick({}, lambda s: [P("a")])
    out = l.tick({}, lambda s: [P("a"), P("b", tier=2)])
    assert out["bet"]["id"] == "b" and out["result"][0]["outcome"] == "cancelled" and l.trust("a") == 0.5


def test_small_advantage_does_not_take_over():
    l, f = loop(); l.tick({}, lambda s: [P("a", want=.9)])
    assert l.tick({}, lambda s: [P("a", want=.9), P("b", want=1.0)])["bet"]["id"] == "a"
    assert l.tick({}, lambda s: [P("a", want=.9), P("b", want=1.0)])["bet"]["id"] == "a"
    l.kernel.score["b"] = [9, 1]
    assert l.tick({}, lambda s: [P("a", want=.9), P("b", want=1.0)])["bet"]["id"] == "b"


def test_stated_failure_is_a_miss_now_and_withdrawal_is_not():
    l, f = loop(); l.tick({}, lambda s: [P("a")])
    assert l.tick({}, lambda s: [P("a", fail="fell")])["result"][0]["why"] == "fell" and l.trust("a") == 1 / 3
    l.tick({}, lambda s: [P("c")])
    assert l.tick({}, lambda s: [])["result"][0]["outcome"] == "cancelled" and l.trust("c") == 0.5


def test_fault_freezes_the_clock():
    l, f = loop(); l.tick({}, lambda s: [P("a")]); f.frozen = True
    for _ in range(50): out = l.tick({}, lambda s: [P("a")])
    assert out["bet"]["act"] == "damp" and l.open["age"] == 0


def test_act_streams_and_idle_never_bets():
    l, f = loop(); n = iter(range(9))
    act = lambda s: [P("a") | {"act": next(n)}]
    assert [l.tick({}, act)["bet"]["act"] for _ in range(3)] == [0, 1, 2]
    l, f = loop(); out = l.tick({}, lambda s: [{"id": "s", "idle": True, "act": 7}])
    assert out["bet"]["act"] == 7 and l.open is None


def test_restore_counts_nothing_twice():
    l, f = loop(); l.kernel.score["a"] = [5, 2]; l.count = 10
    saved = json.loads(json.dumps(l.record())); m, _ = loop()
    m.restore(saved, [{"n": 9, "id": "a", "outcome": "kept"}, {"n": 11, "id": "a", "outcome": "missed"}])
    assert m.kernel.score["a"] == [5, 3] and m.count == 11


def test_memory_is_about_twenty():
    l, f = loop(); l.kernel.score["a"] = [1, 60]; l._forget("a")
    for _ in range(20): l.kernel.score["a"][0] += 1; l._forget("a")
    assert l.trust("a") > .5
