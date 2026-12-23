"""Run from the kit folder: python3 -I -B tests/test_L07.py"""
import inspect
import math
import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "public"), str(ROOT / "studies")]
import L07
from campaign import observation
from catalog import LABS

REGIMES = LABS["L07"]["regimes"]
OPEN = [[(b, a) for b, a in L07.neighbours(c)] for c in range(L07.N)]


def corridor(kind, trips=12, share=None):
    """Hand-built: one object in the middle of the direct route; going round costs two extra steps.
    The deepest contact is certain; contact outcome is set by the luck table."""
    w = object.__new__(L07.World)
    w.phys, w.brush = dict(L07.PHYS), 0.0
    row = lambda y, a, b: {y * L07.W + x for x in range(a, b)}
    free = row(3, 1, 8) | row(4, 3, 6)  # straight aisle with a side loop around x = 4
    w.nav = [[(b, a) for b, a in L07.neighbours(c) if b in free] if c in free else [] for c in range(L07.N)]
    s, g = 3 * L07.W + 1, 3 * L07.W + 7
    w.trips = [(s, g) if i % 2 == 0 else (g, s) for i in range(trips)]
    w.things = [(L07.xy(3 * L07.W + 4), 0.1, kind == "hard", trips)] if kind else []
    v = 0.99 if share is None else share
    w.luck = [[[(0.5, v, 0.5, 0.5, 0.0, 0.0)] * L07.N for _ in range(3)] for _ in range(trips)]
    return w


def fork(top=None, bottom=None, brush_first=False, trips=12):
    """Two equally long ways round a ring. The baseline's fixed tie-break takes one of them, called top."""
    w = corridor(None, trips)
    at = lambda x, y: y * L07.W + x
    ring = {at(x, y) for x in range(2, 7) for y in (2, 4)} | {at(2, 3), at(6, 3)}
    w.nav = [[(b, a) for b, a in L07.neighbours(c) if b in ring] if c in ring else [] for c in range(L07.N)]
    s, g = at(2, 3), at(6, 3)
    w.trips = [(s, g)] * trips
    path = L07.route(w.nav, L07.plan(w.nav, g, L07.NOPEN), L07.NOPEN, s, g)
    mine = path[2][1]
    other = at(mine % L07.W, 6 - mine // L07.W)
    w.things = [(L07.xy(c), 0.1, kind == "hard", trips) for c, kind in ((mine, top), (other, bottom)) if kind]
    if brush_first:  # one brush by nothing at all, on trip 0, on the baseline's way
        w.brush = 0.6
        w.luck = [[[(0.5, 0.5, 0.5 if (t, c) == (0, mine) else 0.9, 0.5, 0.0, 0.0) for c in range(L07.N)]
                   for _ in range(3)] for t in range(trips)]
    return w


def play(world, method):
    cls, knobs = L07.ARMS[method]
    return L07.run([world], lambda nav: cls(nav, **knobs))


class Contract(unittest.TestCase):
    def test_catalog_and_output(self):
        self.assertEqual(set(L07.REGIMES), set(REGIMES))
        self.assertEqual(set(L07.ARMS), {"base", *LABS["L07"]["arms"]})
        for regime in REGIMES:
            for m in L07.ARMS:
                x = L07.evaluate(m, regime, 31)
                observation(x)
                self.assertEqual(tuple(x["metrics"]), L07.KEYS)
                self.assertEqual(x["metrics"]["trips"], L07.TRIPS * L07.EPISODES)
                self.assertTrue(0 < x["score"] < 1)

    def test_no_state_between_calls(self):
        a = L07.evaluate("H", REGIMES[0], 32)
        for m in L07.ARMS:
            L07.evaluate(m, REGIMES[1], 33)
        self.assertEqual(a, L07.evaluate("H", REGIMES[0], 32))

    def test_only_evaluate_sees_the_method_name(self):
        for f in (L07.World, L07.build, L07.run, L07.episode, L07.plan, L07.next_step):
            self.assertNotIn("method", inspect.getsource(f))
            self.assertNotIn("ARMS", inspect.getsource(f))

    def test_policies_leave_the_world_and_its_luck_untouched(self):
        ws = L07.build(REGIMES[2], 34, episodes=1)
        before = repr(vars(ws[0]))
        for m in L07.ARMS:
            play(ws[0], m)
        self.assertEqual(before, repr(vars(ws[0])))


class Mechanism(unittest.TestCase):
    def test_every_arm_equals_baseline_without_saves(self):
        """All arms share the failure rule: if every contact fails, saves cannot matter."""
        base = play(corridor("hard", share=0.0), "base")
        self.assertGreater(base["metrics"]["failures"], 0)
        for m in L07.ARMS:
            self.assertEqual(play(corridor("hard", share=0.0), m), base, m)

    def test_every_arm_equals_baseline_without_contacts(self):
        for m in L07.ARMS:
            self.assertEqual(play(corridor(None), m), play(corridor(None), "base"))

    def test_each_arm_takes_the_equal_way_after_saves(self):
        base = play(fork("soft"), "base")["metrics"]
        self.assertEqual(base["saves"], base["trips"])
        for m in "ABCDEFGH":
            self.assertLess(play(fork("soft"), m)["metrics"]["saves"], base["saves"], m)

    def test_policy_specific_memory(self):
        cell, point = 30, L07.xy(30)
        make = lambda m, **k: L07.ARMS[m][0](OPEN, **{**L07.ARMS[m][1], **k})
        feel = lambda p, failed=False: p.report(failed, point, 29, cell, 0, 0)
        b = make("B", w=2.0, ttl=3); feel(b)
        self.assertEqual(b.penalties()[0][cell], 2.0)
        b.new_trip(4)
        self.assertEqual(b.penalties()[0][cell], 0.0)
        d = make("D", w=2.0); feel(d)
        self.assertEqual([row[cell] for row in d.penalties()], [2.0, 0, 0, 0])
        e = make("E", w=2.0, window=9); feel(e)
        self.assertEqual(e.penalties()[0][cell], 0.0)
        feel(e)
        self.assertEqual(e.penalties()[0][cell], 2.0)
        f = make("F", w=2.0, keep=0.5); feel(f)
        f.clean(29, 30, 0, 0)
        self.assertEqual(f.penalties()[0][cell], 1.0)
        f.clean(2, 3, 0, 0)
        self.assertEqual(f.penalties()[0][cell], 1.0)
        g = make("G"); feel(g)
        self.assertTrue(g.wants_probe(cell))
        g.probed(cell, False)
        self.assertFalse(g.wants_probe(cell))
        h = make("H", fade=0.5); feel(h)
        first = h.penalties()[0][cell]
        h.new_trip(1)
        self.assertTrue(0 < h.penalties()[0][cell] < first)

    def test_removed_object_no_longer_matters(self):
        w = corridor("hard")
        w.things = [(*w.things[0][:3], 5)]
        mid = 3 * L07.W + 4
        self.assertGreater(w.risk(4, mid - 1, mid, 0)[0], 0)
        self.assertEqual(w.risk(5, mid - 1, mid, 0)[0], 0)

    def test_sideways_is_narrower(self):
        w = corridor("hard")
        mid = 3 * L07.W + 4
        x, y = L07.xy(mid)
        w.things = [((x, y + 0.24), 0.05, True, 12)]
        self.assertGreater(w.risk(0, mid - 1, mid, 0)[0], 0)
        self.assertEqual(w.risk(0, mid - 1, mid, 1)[0], 0)


class Counterexamples(unittest.TestCase):
    def test_blacklist_paralyses_when_the_only_way_brushes(self):
        w = corridor("soft")
        loop = {4 * L07.W + x for x in range(3, 6)}
        w.nav = [[] if c in loop else [(b, a) for b, a in n if b not in loop] for c, n in enumerate(w.nav)]
        self.assertGreater(play(w, "A")["metrics"]["paralysed"], 0)
        self.assertEqual(play(w, "base")["metrics"]["paralysed"], 0)

    def test_favourite_loses_when_a_stray_brush_steers_it_into_a_blocker(self):
        """Nothing stood on the usual way. Remembering the brush moves C to the equal way, which is blocked."""
        base, c = (play(fork(None, "hard", brush_first=True), m) for m in ("base", "C"))
        self.assertEqual(base["metrics"]["failures"], 0)
        self.assertGreater(c["metrics"]["failures"], 0)
        self.assertLess(c["score"], base["score"])


class Bound(unittest.TestCase):
    def test_clairvoyant_bound_holds_for_every_arm(self):
        from aux_L07 import clairvoyant
        for regime in REGIMES:
            ws = L07.build(regime, 35, episodes=3)
            top = clairvoyant(ws)
            for m, (cls, k) in L07.ARMS.items():
                self.assertLessEqual(L07.run(ws, lambda nav: cls(nav, **k))["score"], top + 1e-12)


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT / "tests"))
    unittest.main()
