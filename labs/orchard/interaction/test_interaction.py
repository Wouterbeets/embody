"""Focused tests. Usage: python3 -I -B test_interaction.py KIT"""
import copy
import inspect
import math
import os
import sys
import unittest

KIT = os.path.abspath(sys.argv.pop(1))
sys.path[:0] = [KIT + "/public", os.path.dirname(os.path.abspath(__file__))]
import interaction as I  # noqa: E402

SWAY, STILL, ROUGH = "swaying waist", "still waist", "swaying waist, uneven delay"
CLEAN = {"px": 1e-6, "depth": 1e-6, "cam_rot": 0.0, "cam_pos": 0.0, "joint": 0.0, "drift": 0.0, "push": 0.0, "foreign": 0.0}


class Spy(I.ArrivalClock):
    """Records what the evaluator hands to a policy."""

    def __init__(self):
        super().__init__()
        self.heard, self.asked = [], []

    def header(self, m):
        super().header(m)
        self.heard.append(m)

    def when(self, m, now, log, belief, marks):
        self.asked.append((now, m["arrival"]))
        return super().when(m, now, log, belief, marks)


def spied(world, look=I.EarlyLook):
    p = I.Policy(look, Spy)
    return I.episode(p, world), p.clock


class Fairness(unittest.TestCase):
    def test_names_are_read_only_when_building_a_policy(self):
        for part in (I.World, I.Belief, I.Log, I.absorb, I.episode, I.block):
            self.assertEqual(set(inspect.signature(part).parameters) & {"name", "arm_name", "method"}, set())
        for part in (I.World, I.episode, I.absorb, I.block):
            for word in ('"AB"', '"control"', "LateLook", "EarlyLook", "FusedClock", "ArrivalClock"):
                self.assertNotIn(word, inspect.getsource(part))

    def test_arms_are_the_four_combinations(self):
        kinds = {a: (type(I.policy(a).look), type(I.policy(a).clock), I.policy(a).filter) for a in I.ARMS}
        self.assertEqual(kinds, {"control": (I.EarlyLook, I.ArrivalClock, {}), "A": (I.LateLook, I.ArrivalClock, {}),
                                 "B": (I.EarlyLook, I.FusedClock, {}), "AB": (I.LateLook, I.FusedClock, {})})

    def test_outside_events_do_not_depend_on_the_arm(self):
        for c in I.CONDITIONS:
            worlds = [I.World(c, 5) for _ in I.ARMS]
            before = [copy.deepcopy({k: v for k, v in w.__dict__.items() if k not in ("arm", "moved")}) for w in worlds]
            for a, w in zip(I.ARMS, worlds):
                I.episode(I.policy(a), w)
            for b, w in zip(before, worlds):
                self.assertEqual(b, before[0])
                self.assertEqual({k: w.__dict__[k] for k in b}, b)

    def test_repeatable(self):
        for a in I.ARMS:
            self.assertEqual(I.block(lambda: I.policy(a), ROUGH, 3, 3), I.block(lambda: I.policy(a), ROUGH, 3, 3))

    def test_messages_hold_no_capture_time(self):
        _, spy = spied(I.World(SWAY, 1))
        for m in spy.heard:
            self.assertEqual(set(m), {"arrival", "stamp", "target", "tip", "marks"})

    def test_nothing_is_used_before_it_arrives(self):
        for look in (I.EarlyLook, I.LateLook):
            _, spy = spied(I.World(ROUGH, 2), look)
            self.assertTrue(all(arrival <= now for now, arrival in spy.asked))

    def test_later_frames_cannot_change_earlier_choices(self):
        for a in ("A", "AB"):
            w1, w2 = I.World(SWAY, 9), I.World(SWAY, 9)
            for f in w2.frames:
                if f["arrival"] > 2.0:
                    f["noise"] = [(50.0, -50.0, 0.2)] * 6
            logs = []
            for w in (w1, w2):
                seen, real = [], w.drift
                w.drift = lambda tick, speed, seen=seen, real=real: (seen.append((tick, speed)), real(tick, speed))
                I.episode(I.policy(a), w)
                logs.append([x for x in seen if x[0] * I.DT <= 2.0])
            self.assertEqual(*logs)

    def test_equal_frame_budget(self):
        for c in I.CONDITIONS:
            for s in range(12):
                for a in I.ARMS:
                    self.assertLessEqual(I.episode(I.policy(a), I.World(c, s))["used"], I.SHARED + I.EXTRA)
        for s in range(12):
            self.assertEqual(I.episode(I.policy("AB"), I.World(SWAY, s))["used"], 8)

    def test_both_schedules_slow_down_only_for_reach_frames(self):
        self.assertEqual(I.episode(I.policy("B"), I.World(SWAY, 4))["ticks"], I.TICKS_T + I.SETTLE)
        self.assertGreater(I.episode(I.policy("AB"), I.World(SWAY, 4))["ticks"], I.TICKS_T + I.SETTLE)

    def test_mean_delay_is_what_every_clock_assumes(self):
        for c in I.CONDITIONS:
            d = [f["arrival"] - f["t"] for s in range(300) for f in I.World(c, s).frames[:40]]
            self.assertAlmostEqual(sum(d) / len(d), I.MEAN_DELAY, delta=0.003)


class Mechanism(unittest.TestCase):
    def test_perfect_knowledge_succeeds(self):
        for c in I.CONDITIONS:
            r = [I.episode(I.policy("control"), I.World(c, s, {"aim": "truth"})) for s in range(15)]
            self.assertGreater(sum(x["value"] for x in r) / 15, 0.9)

    def test_filter_finds_the_target_with_clean_frames_and_true_times(self):
        for look in ("early", "late"):
            r = I.episode(I.reference(f"{look} perfect"), I.World(SWAY, 6, CLEAN))
            self.assertLess(r["end"], 0.003)

    def test_timing_error_alone_displaces_the_reach(self):
        def end(name):
            return sum(I.episode(I.reference(name), I.World(SWAY, s, dict(CLEAN, own=0.05)))["end"] for s in range(12)) / 12
        self.assertGreater(end("early arrival"), 2 * end("early perfect"))

    def test_fused_clock_finds_the_time_when_the_picture_is_clear(self):
        def error(name):
            return sum(I.episode(I.reference(name), I.World(SWAY, s, CLEAN))["clock"] for s in range(12)) / 12
        self.assertLess(error("late fused"), 0.6 * error("late arrival"))

    def test_fused_clock_stays_within_its_bound(self):
        class Check(I.FusedClock):
            def when(me, m, *rest):
                t = super().when(m, *rest)
                self.assertLessEqual(abs(t[0] - me.base(m)), me.BOUND + 1e-9)
                return t
        for s in range(8):
            I.episode(I.Policy(I.LateLook, Check), I.World(ROUGH, s))

    def test_fused_clock_fails_when_the_delay_is_outside_its_bound(self):
        """The favourite's own failure: a true delay 100 ms longer than commissioned."""
        w = I.World(SWAY, 3, CLEAN)
        for f in w.frames:
            f["arrival"] += 0.10
        self.assertGreater(I.episode(I.policy("AB"), w)["clock"], 0.03)

    def test_late_look_is_late(self):
        _, spy = spied(I.World(SWAY, 8), I.LateLook)
        late = [now for now, _ in spy.asked if now > I.START + 0.5]
        self.assertEqual(len(late), I.EXTRA)
        self.assertGreater(min(late), I.START + I.LATE * I.TICKS_T * I.DT)

    def test_unseen_reach_cannot_gain_from_the_late_look(self):
        """Blank frames during the reach: the late arm keeps only two frames and must not beat the control."""
        def score(a, blank):
            total = 0.0
            for s in range(40):
                w = I.World(SWAY, s)
                if blank:
                    real = w.photograph
                    w.photograph = lambda f, q, real=real: dict(real(f, q), **({"target": None, "tip": None} if f["arrival"] > I.START else {}))
                total += I.episode(I.policy(a), w)["value"]
            return total / 40
        self.assertLess(score("A", True), score("control", True))

    def test_dissections_use_two_different_times(self):
        w = I.World(SWAY, 3)
        for name, moved in (("late arm time only", 0), ("late pose time only", 1)):
            seen = []
            p = I.reference(name)
            real = p.clock.when
            p.clock.when = lambda m, *rest, real=real, p=p: (seen.append((real(m, *rest), p.clock.base(m))), seen[-1][0])[1]
            I.episode(p, I.World(SWAY, 3))
            self.assertTrue(all(t[1 - moved] == base for t, base in seen))
            self.assertTrue(any(t[moved] != base for t, base in seen))
        self.assertTrue(math.isfinite(w.target[0]))


if __name__ == "__main__":
    unittest.main()
