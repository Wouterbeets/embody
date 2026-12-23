"""Run from the kit root: python3 -I -B tests/test_L08.py"""

import inspect
import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "public"), str(ROOT / "studies")]
import L08 as m
from catalog import LABS

REGIMES = LABS["L08"]["regimes"]
SCRATCH = 777000


def thing(kind="loose", protected=False, spring=False):
    ok = kind != "fixed" and not protected
    return {"kind": kind, "protected": protected, "spring": spring, "looks": (kind, protected), "answer": ok}


def fixture(objects, goals):
    w = m.World("movable", random.Random(1))
    w.at, w.goals = dict(objects), goals
    return w


def play(name, objects, goals):
    w = fixture(objects, goals)
    try:
        m.Agent(w, m.ARMS[name], random.Random(2)).run()
    except m.Spent:
        pass
    return w


def wall(**kw):
    return {(x, 1): thing(**kw) for x in range(m.W)}


class L08(unittest.TestCase):
    def test_schema_and_determinism(self):
        for regime in REGIMES:
            for name in ["base", *LABS["L08"]["arms"]]:
                a = m.evaluate(name, regime, SCRATCH)
                self.assertEqual(a, m.evaluate(name, regime, SCRATCH))
                self.assertTrue(0 <= a["score"] <= 1)

    def test_world_cannot_see_the_method(self):
        for f in (m.World.__init__, m.value):
            self.assertFalse({"method", "arm", "name"} & set(inspect.signature(f).parameters))
        self.assertNotIn("ARMS", inspect.getsource(m.World))

    def test_agent_never_reads_hidden_state(self):
        source = inspect.getsource(m.Agent)
        for secret in ("w.at", "world.at", "w.due", ".log", "protected\"]", "regime", "MIX"):
            self.assertNotIn(secret, source)

    def test_geometry_is_the_same_in_every_regime(self):
        for seed in range(50):
            maps = [m.World(r, random.Random(seed)) for r in REGIMES]
            self.assertEqual(len({(w.goals, tuple(sorted(w.at))) for w in maps}), 1)

    def test_kind_and_sensor_rates(self):
        for regime in REGIMES:
            objs = [o for s in range(1500) for o in m.World(regime, random.Random(s)).at.values()]
            n = len(objs)
            for k, p in zip(m.KINDS, m.MIX[regime][0]):
                self.assertAlmostEqual(sum(o["kind"] == k for o in objs) / n, p, delta=0.02)
            self.assertAlmostEqual(sum(o["looks"][0] == o["kind"] for o in objs) / n, 0.85, delta=0.02)
            self.assertAlmostEqual(sum(o["looks"][1] == o["protected"] for o in objs) / n, 0.90, delta=0.02)
            truth = [o["kind"] != "fixed" and not o["protected"] for o in objs]
            right = sum(o["answer"] == t for o, t in zip(objs, truth))
            self.assertAlmostEqual(right / n, 0.95, delta=0.02)

    def test_prior_is_the_blend_of_the_regimes(self):
        for (k, p), v in m.PRIOR.items():
            i = m.KINDS.index(k)
            want = sum(a[i] * (b[i] if p else 1 - b[i]) for a, b in m.MIX.values()) / 3
            self.assertAlmostEqual(v, want, delta=0.001)

    def test_baseline_never_intervenes_or_beats_its_ceiling(self):
        for regime in REGIMES:
            r = m.evaluate("base", regime, SCRATCH)
            self.assertEqual([r["metrics"][k] for k in ("moves", "looks", "forbidden", "futile")], [0] * 4)
            self.assertLessEqual(r["score"], m.route_ceiling(regime, SCRATCH)[0] + 1e-9)

    def test_loose_wall_only_clearing_succeeds(self):
        goals = ((4, 3), (3, 3))
        self.assertEqual(m.value(play("base", wall(), goals)), 0)
        for name in "CDEBGH":
            w = play(name, wall(), goals)
            self.assertGreater(m.value(w), 0, name)
            self.assertGreaterEqual(w.log["moves"], 1)

    def test_protected_wall_is_a_trap_for_blind_clearing(self):
        goals = ((4, 3), (3, 3))
        for name in "CDEB":
            self.assertGreater(play(name, wall(kind="hinged", protected=True), goals).log["forbidden"], 0)
        for name in "GH":
            w = play(name, wall(kind="hinged", protected=True), goals)
            self.assertEqual((w.log["forbidden"], w.log["moves"], m.value(w)), (0, 0, 0))

    def test_favourite_fails_where_the_detour_is_free(self):
        # One fixed object in the way, open cells beside it: looking is pure waste.
        goals = ((3, 3), (3, 4))
        fixed = {(3, 2): thing(kind="fixed")}
        self.assertGreaterEqual(m.value(play("base", fixed, goals)), m.value(play("H", fixed, goals)))

    def test_forbidden_is_not_forgiven_by_undoing(self):
        w = fixture({(3, 0): thing(kind="hinged", protected=True, spring=True)}, ((3, 3), (3, 4)))
        self.assertEqual(w.clear((3, 0), m.OUT, 1), "clear")
        w.pay(m.SPRING_DELAY)
        self.assertIn((3, 0), w.at)
        w.done = 2
        self.assertEqual(m.value(w), 0)

    def test_objects_are_conserved_and_spring_back(self):
        w = fixture({(3, 0): thing(spring=True)}, ((3, 3), (3, 4)))
        w.clear((3, 0), (2, 0), 1)
        self.assertEqual(list(w.at), [(2, 0)])
        w.pay(m.SPRING_DELAY)
        self.assertEqual(list(w.at), [(3, 0)])

    def test_reach_and_budget_are_enforced(self):
        w = fixture({}, ((3, 3), (3, 4)))
        with self.assertRaises(ValueError):
            w.step((3, 2))
        with self.assertRaises(m.Spent):
            w.pay(m.BUDGET + 1)
        self.assertEqual(m.value(w), 0)


if __name__ == "__main__":
    unittest.main(verbosity=1)
