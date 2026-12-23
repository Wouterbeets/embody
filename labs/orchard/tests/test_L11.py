"""python3 -I -B tests/test_L11.py  (from the kit folder)"""
import copy, importlib.util, inspect, sys, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from catalog import LABS

spec = importlib.util.spec_from_file_location("L11", ROOT / "studies/L11.py")
L = importlib.util.module_from_spec(spec)
spec.loader.exec_module(L)
ARMS = ["base", *"ABCDEFGH"]
REG = list(L.MIX)


def play(arm, w, spy=None):
    p = L.KIND[arm](w.hist, L.C, **L.TUNED[arm])
    if spy is not None:
        act = p.act
        def wrapped(t):
            out = act(t)
            spy.append((t, tuple(out), tuple(p.alt)))
            return out
        p.act = wrapped
    return L.simulate(w, p)


def quiet(p=0.9):
    """No fault, no slump, no receipt noise, every attempt succeeds."""
    w = L.World(REG[0], 1)
    T, S = L.C["T"], L.C["S"]
    w.p, w.fault, w.slump = [p] * S, {}, [[0] * T for _ in range(S)]
    w.u, w.flip, w.hist = [0.0] * T, [False] * T, [[1] * 27 + [0] * 3 for _ in range(S)]
    w.fix_u = [[0.0] * 40 for _ in range(S)]
    w.nudge_u = [[0.0] * 40 for _ in range(S)]
    w.probe_u = [[(0.0, 0.0)] * 40 for _ in range(S)]
    return w


def broken(on=100, **k):
    w = quiet()
    w.u = [0.5] * L.C["T"]
    w.fault = {0: dict(dict(on=on, sev=0.1, fixable=True, shallow=False, alt=True), **k)}
    return w


class T(unittest.TestCase):
    def test_catalog(self):
        self.assertEqual(REG, LABS["L11"]["regimes"])
        self.assertEqual(sorted(L.KIND), sorted(L.TUNED))

    def test_deterministic_and_stateless(self):
        a = L.block(L.KIND["H"], L.TUNED["H"], REG[2], 5, episodes=4)
        L.block(L.KIND["D"], L.TUNED["D"], REG[1], 9, episodes=4)
        self.assertEqual(a, L.block(L.KIND["H"], L.TUNED["H"], REG[2], 5, episodes=4))

    def test_world_unchanged_by_play(self):
        for arm in ARMS:
            w = L.World(REG[2], 77)
            before = copy.deepcopy(w.__dict__)
            play(arm, w)
            self.assertEqual(before, w.__dict__)

    def test_world_and_scoring_never_see_method(self):
        for f in (L.World.__init__, L.simulate):
            self.assertNotIn("method", inspect.getsource(f))
        saved = dict(L.KIND), dict(L.TUNED)
        try:  # swapping names swaps results exactly
            want = L.evaluate("H", REG[1], 3)
            L.KIND["A"], L.TUNED["A"] = L.KIND["H"], L.TUNED["H"]
            self.assertEqual(want, L.evaluate("A", REG[1], 3))
        finally:
            L.KIND.update(saved[0]); L.TUNED.update(saved[1])

    def test_no_future_leak(self):
        """Rewriting everything after tick 300 cannot change any earlier order."""
        for arm in ARMS:
            for seed in range(6):
                w, a, b = L.World(REG[2], seed), [], []
                play(arm, w, a)
                v = copy.deepcopy(w)
                v.u[301:] = [1 - x for x in v.u[301:]]
                v.flip[301:] = [not x for x in v.flip[301:]]
                v.station[301:] = [(x + 1) % 4 for x in v.station[301:]]
                for f in v.fault.values():
                    if f["on"] > 300:
                        f["fixable"], f["on"] = not f["fixable"], 599
                play(arm, v, b)
                self.assertEqual(a[:301], b[:301], (arm, seed))

    def test_nobody_calls_on_a_perfect_line(self):
        for arm in ARMS:
            r = play(arm, quiet())
            self.assertEqual((r["good"], r["spend"]), (L.C["T"], 0), arm)

    def test_every_mechanism_repairs_a_plain_fault(self):
        for arm in ARMS:
            r = play(arm, broken())
            self.assertEqual(r["repairs"], 1, arm)
            self.assertGreater(r["good"] - r["spend"], play_never(broken()), arm)

    def test_mechanisms_actually_run(self):
        tot = {a: dict(visits=0, probes=0, nudges=0) for a in ARMS}
        for a in ARMS:
            for s in range(40):
                r = play(a, L.World(REG[s % 3], s))
                for k in tot[a]:
                    tot[a][k] += r[k]
        for a in ARMS:
            self.assertGreater(tot[a]["visits"], 0, a)
            self.assertEqual(tot[a]["probes"] > 0, a in "GH", a)
            self.assertEqual(tot[a]["nudges"] > 0, a == "F", a)

    def test_accounting(self):
        class Two(L.Policy):
            def see(self, t, s, x):
                if t == 110: self.out += [("wake", 0)]
                if t == 115: self.out += [("wake", 1), ("wake", 0)]  # repeat of 0 is free and ignored
                if t == 200: self.out += [("wake", 2), ("nudge", 2), ("probe", 2)]
        w = broken()
        r = L.simulate(w, Two(w.hist, L.C))
        self.assertEqual(r["spend"], 8 + 4 + 8 + 2 + 1.5)
        self.assertEqual((r["visits"], r["false_wakes"], r["repairs"]), (3, 2, 1))
        lost = sum(1 for t in range(100, 126) if w.station[t] == 0)  # call at 110, arrival at 126
        self.assertEqual(r["good"], L.C["T"] - lost)
        self.assertAlmostEqual(r["missed"], lost * 0.9 * 0.9)

    def test_nudge_only_repairs_shallow(self):
        class N(L.Policy):
            def see(self, t, s, x):
                if t == 110: self.out.append(("nudge", 0))
        for shallow in (True, False):
            w = broken(shallow=shallow)
            self.assertEqual(L.simulate(w, N(w.hist, L.C))["repairs"], int(shallow))

    def test_favourite_fails_when_diagnosis_lies(self):
        """H buys advice. If the diagnosis keeps saying 'unfixable' about a fixable fault, base wins."""
        w = broken()
        w.probe_u = [[(0.99, 0.1)] * 40 for _ in range(4)]
        h, b = play("H", w), play("base", w)
        self.assertGreater(h["probes"], 0)
        self.assertLess(h["good"] - h["spend"], b["good"] - b["spend"])


def play_never(w):
    r = L.simulate(w, L.Policy(w.hist, L.C))
    return r["good"] - r["spend"]


if __name__ == "__main__":
    unittest.main()
