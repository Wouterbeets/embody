"""Fast offline checks. Run: python3 -I -B test_runner.py"""

import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import campaign as c


def sample():
    h = c.make_header("L01")
    result = {"score": 0.5, "metrics": {"n": 1}}
    rows = []
    for key, arm, _, seed in c.keys(h):
        value = 0.75 if arm == "B" else 0.25
        rows.append(
            {"id": key, "seed": seed, "base": deepcopy(result), "candidate": dict(result, score=value)}
        )
    return h, rows


class Checks(unittest.TestCase):
    def test_pairing(self):
        h, rows = sample()
        self.assertEqual((len(rows), len({r["seed"] for r in rows})), (288, 36))
        self.assertEqual({a for _, a, _, _ in c.keys(h)}, set("ABCDEFGH"))
        self.assertEqual(len(c.LABS), 16)

    def test_joins(self):
        h, rows = sample()
        parts = [c.packet(h, rows[i::4]) for i in range(4)]
        self.assertEqual(c.join(h, parts[::-1]), c.packet(h, rows))
        with self.assertRaisesRegex(ValueError, "incomplete"):
            c.join(h, parts[:3])
        with self.assertRaisesRegex(ValueError, "duplicate"):
            c.join(h, parts + [parts[0]])

    def test_corruption(self):
        h, rows = sample()
        d = c.packet(h, rows)
        d["rows"][0]["base"]["score"] = 0.1
        with self.assertRaisesRegex(ValueError, "corruption"):
            c.validate(d, h)
        with self.assertRaisesRegex(ValueError, "control"):
            c.validate(c.packet(h, rows), h)
        with self.assertRaisesRegex(ValueError, "source"):
            c.validate(d, dict(h, source="other"))

    def test_rejects_bad_seed_and_score(self):
        h, rows = sample()
        rows[0]["seed"] = -1
        with self.assertRaisesRegex(ValueError, "seed"):
            c.validate(c.packet(h, rows), h)
        for bad in (True, 1.1, float("nan")):
            with self.assertRaises(ValueError):
                c.observation({"score": bad, "metrics": {"n": 2}})

    def test_confirmation_lock(self):
        h, rows = sample()
        dev = c.packet(h, rows)
        final = c.make_header("L01", dev, "integration-only")
        self.assertEqual(final["arms"], ["B"])
        self.assertEqual(len(list(c.keys(final))), 36)
        self.assertTrue({x[3] for x in c.keys(h)}.isdisjoint(x[3] for x in c.keys(final)))
        with self.assertRaisesRegex(ValueError, "incomplete"):
            c.make_header("L01", c.packet(h, rows[1:]), "integration-only")
        with self.assertRaisesRegex(ValueError, "nonce"):
            c.make_header("L01", dev)
        rows[1]["candidate"]["score"] = 0.22
        altered = c.make_header("L01", c.packet(h, rows), "integration-only")
        with self.assertRaisesRegex(ValueError, "frozen"):
            c.validate(c.packet(final, []), altered)

    def test_real_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp) / "a.json", Path(tmp) / "b.json"
            h = c.make_header("L01")
            c.run(h, a, (0, 1), 1)
            c.run(h, a, (0, 1), 2)
            c.run(h, b, (0, 1), 3)
            self.assertEqual(a.read_bytes(), b.read_bytes())
            self.assertEqual(len(c.read(a)["rows"]), 3)
            with self.assertRaisesRegex(ValueError, "another shard"):
                c.run(h, a, (1, 4), 1)

    def test_geometry(self):
        import prim_bodyview as eye

        q = [0.0] * 43
        for side in ("left", "right"):
            q[12] = q[14] = 0
            zero = eye.arm_in_view(q, side)[0]
            q[12] = 0.3
            q[14] = -0.25
            self.assertEqual(zero, eye.arm_in_view(q, side)[0])
        self.assertFalse(eye.in_view((100, 120, -0.4)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
