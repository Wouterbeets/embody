import json
import subprocess
import sys
import unittest
from pathlib import Path

KIT = Path(__file__).resolve().parents[1] / "kit"
try:
    import mujoco  # noqa: F401
except ImportError:
    mujoco = None


@unittest.skipUnless(mujoco, "needs mujoco and mujoco-menagerie")
class Kits(unittest.TestCase):
    def play(self, *cmd):
        r = subprocess.run([sys.executable, *map(str, cmd)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        return json.loads(r.stdout.splitlines()[-1])

    def test_g1_champion_gets_up_and_walks_and_repeats_exactly(self):
        cmd = (KIT / "g1floor/world.py", KIT / "g1floor/champion", "plain", 5)
        first = self.play(*cmd)
        self.assertGreater(first["score"], .85)
        self.assertEqual(first, self.play(*cmd))

    def test_walker_survives_a_payload(self):
        out = self.play(KIT / "robo12/play.py", KIT / "robo12/champion", "payload", 1)
        self.assertEqual(out["guards"]["falls"], 0)


if __name__ == "__main__":
    unittest.main()
