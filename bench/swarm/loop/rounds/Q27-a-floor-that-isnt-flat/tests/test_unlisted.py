"""STOP if you build, tune or grow bodies for this track: don't read on, and don't quote this file in a card, a brief or a report.

These are the tests of the troubles that only exams draw.




















"""
import json
import subprocess
import sys
import unittest
from pathlib import Path

from test_rough import KIT, CHAMPION, hold, rough, world


class Unlisted(unittest.TestCase):
    def test_a_shifted_encoder_lies_in_every_format(self):
        for schema in (1, 2, 3):
            true, off = (world([dict(t=0, kind="firmware", version=schema)] + e) for e in ([], [dict(t=0, kind="zero_shift", joint=9, rad=.1)]))
            a, b = [], []
            for w, out in ((true, a), (off, b)):
                w.tick(0, True)
                m = w.obs()
                q = m["q"] if schema == 1 else m["joints"]["pos"] if schema == 2 else [v["pos_deg"] / 57.29577951 for v in m["joints"].values()]
                out.extend(q)
            gaps = [round(y - x, 3) for x, y in zip(a, b)]
            self.assertEqual(gaps, [0.] * 9 + [.1, 0., 0.])

    def test_a_low_battery_weakens_every_motor(self):
        full, low = world(), world([dict(t=0, kind="low_battery", gain=.7)])
        for w in (full, low):
            w.command([.5] * 12, 0)
            w.tick(0, True)
        for a, b in zip(full.data.actuator_force, low.data.actuator_force):
            self.assertAlmostEqual(float(b), .7 * float(a), places=6)

    def test_a_worn_sole_slips_on_one_side(self):
        for relief in (False, (2, .01, 0)):
            w = world([dict(t=0, kind="worn_sole", foot=1, fric=.35)], relief=relief)
            hold(w, 40)
            grip = {k: {round(float(c.friction[0]), 6) for c in w.data.contact[:w.data.ncon] if foot in (c.geom1, c.geom2)} for k, foot in (("l", w.l_foot), ("r", w.r_foot))}
            self.assertEqual(grip, {"l": {1.}, "r": {.35}})

    def test_only_the_printed_result_carries_the_mark(self):
        seed = next(s for s in range(rough.EXAM, rough.EXAM + 99) if rough.troubles("strange", s)[0]["kind"] in rough.unlisted.KINDS)
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            log = Path(d) / "log"
            r = subprocess.run([sys.executable, str(KIT / "play.py"), str(CHAMPION), "strange", str(seed), str(log)], capture_output=True, text=True)
            self.assertEqual(json.loads(r.stdout)["judge"], "unlisted")
            for word in ("unlisted", "judge", *rough.unlisted.KINDS):
                self.assertNotIn(word, log.read_text())


if __name__ == "__main__":
    unittest.main()
