"""python -m unittest discover -s rounds/Q01-walker-senses/tests   (needs numpy, no simulator)"""
import math
import random
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "candidate")]
from formats import CHANNELS, Invented  # noqa: E402
from meaning import AGAIN, POS, VEL, Meaning, flatten  # noqa: E402
from tilt import Tilt  # noqa: E402


def body(seed, ticks):
    """A made-up body whose every joint swings at its own pace, with the noise of the real one."""
    r = random.Random(seed)
    wave = {k: (r.uniform(-.3, .3), r.uniform(.05, .3), r.uniform(6, 25), r.uniform(0, 6)) for k in range(18)}
    for t in range(ticks):
        now = t * .002
        p = [a + b * math.sin(w * now + f) for a, b, w, f in wave.values()]
        v = [b * w * math.cos(w * now + f) for a, b, w, f in wave.values()]
        g = r.gauss
        n = [x + g(0, .003) for x in p]
        m = [x + g(0, .012) for x in v]
        s = dict(zip(("x", "y", "z", "roll", "pitch", "yaw"), n), **dict(zip(("vx", "vy", "vz", "wx", "wy", "wz"), m)))
        s.update(t=t, z=s["z"] * .1 + .9, vz=s["vz"] * .1, roll=n[3] * .2, pitch=n[4] * .2, wx=m[3] * .2, wy=m[4] * .2)
        yield dict(s, q=n[6:], dq=m[6:], contact=[int(t // 60 % 2), int(t // 60 % 2 == 0)], goal=[5.02, -1.63], status="ok")


class Senses(unittest.TestCase):
    def test_every_field_is_found_in_an_unseen_format(self):
        for level in (1, 2, 3):
            fmt, m = Invented(level + 40, level), Meaning()
            for s in body(level, 300):
                m.read(s)
            for s in list(body(level, 300 + AGAIN[-1]))[300:]:
                raw = fmt(s)
                m.read(raw)
            paths = [tuple(map(str, p)) for p, _ in flatten(raw)]
            wrong = []
            for i, c in enumerate(POS + VEL):
                name = c if isinstance(c, str) else c[0] + str(c[1])
                if paths[m.where[i]] != tuple(map(str, fmt.path[name])) or abs(m.scale[i] * fmt.unit[name][0] * fmt.sign[name] - 1) > .01:
                    wrong.append(name)
            self.assertEqual((level, wrong), (level, []))
            self.assertEqual(len(CHANNELS), len(POS + VEL))

    def test_known_format_passes_untouched(self):
        m = Meaning()
        for s in body(1, 5):
            self.assertIs(m.read(s), s)

    def test_a_new_format_before_any_known_one_is_admitted(self):
        self.assertEqual(Meaning().read({"a": 1})["status"], "unreadable")

    def test_tilt_bias_is_found_and_kept_after_a_fall(self):
        r, t = random.Random(1), Tilt()
        for k in range(3000):
            now = k * .002
            true, speed = .05 * math.sin(6 * now), .3 * math.cos(6 * now)
            if k == 2000:
                t.restart()
            bias = -.08 if k > 1000 else 0
            s = t.fix(dict(roll=r.gauss(.0, .004) - bias / 2, pitch=true + bias + r.gauss(0, .004), wx=0., wy=speed + r.gauss(0, .015), wz=0.))
            if not 1000 < k < 1030:
                self.assertLess(abs(s["pitch"] - true) + abs(s["roll"]), .03)
        self.assertAlmostEqual(t.bias[1], -.08, delta=.005)


if __name__ == "__main__":
    unittest.main()
