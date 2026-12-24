"""Seconds, no kitchen:  python3 test_button.py [BODY]     the two new parts on made-up rays and a made-up button"""
import math
import random
import sys
import unittest
from pathlib import Path

BODY = sys.argv.pop(1) if len(sys.argv) > 1 else str(Path(__file__).resolve().parents[1] / "candidate")
sys.path.insert(0, BODY)
from feel import Feeler  # noqa: E402
from panel import PROUD, Panel  # noqa: E402

PARTS = {"mw_start": (0.0, 0.0), "mw_stop": (0.08, 0.0), "mw_handle": (-0.12, 0.14)}       # across, up of the start button


def look(panel, places, dice, too_near=0.85, per=8):
    """The front stands at y = 0 and is entered along +y; the net calls everything too near and is off by 3 pixels now and then."""
    for C in places:
        for _ in range(per):
            for cls, (a, u) in PARTS.items():
                p = (a, -PROUD[cls], 1.4 + u)
                d = [q - c + dice.gauss(0, 0.008) for q, c in zip(p, C)]
                r = math.sqrt(sum(v * v for v in d))
                panel.add(cls, C, [v / r for v in d], too_near * r, 0.8)
    for _ in range(120):
        panel.think()


class Button(unittest.TestCase):
    def test_a_wrong_range_does_not_move_the_button_sideways(self):
        dice = random.Random(1)
        p = Panel(0, 1)
        look(p, [(-0.45, -1.0, 1.35), (-0.2, -1.1, 1.35), (0.3, -1.0, 1.35)], dice)
        x, _, z, _ = p.place("mw_start")
        self.assertLess(abs(x), 0.012)
        self.assertLess(abs(z - 1.4), 0.012)

    def test_from_one_place_only_a_touch_settles_it(self):
        dice = random.Random(2)
        p = Panel(0, 1)
        look(p, [(-0.6, -0.9, 1.35)], dice)
        self.assertGreater(abs(p.place("mw_start")[0]), 0.02)              # range 15 % short, seen at 34 degrees: centimetres to the side
        self.assertGreater(p.place("mw_start")[3], 0.01)                   # and it says so
        self.assertLess(abs(p.place("mw_start", deep=0.0)[0]), 0.008)

    def test_the_finger_finds_a_button_the_eye_misplaced(self):
        dice, spent = random.Random(3), []
        for side in range(-6, 7):
            bx, bz, at = side / 100 + dice.gauss(0, 0.003), dice.gauss(0, 0.004), (0.0, 0.0)
            f = Feeler(lambda deep: (0.0, 0.0, 0.007))
            for n in range(1, 40):
                at = [v + dice.gauss(0, 0.002) for v in at]             # a finger lands within some mm of its aim
                if abs(at[0] - bx) < 0.0165 and abs(at[1] - bz) < 0.011:
                    break
                f.touched(*at, 1.0)
                at = f.next()
            spent.append(n)
        self.assertLess(sum(spent) / len(spent), 8)
        self.assertLess(max(spent), 28)


if __name__ == "__main__":
    unittest.main()
