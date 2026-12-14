import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import run
from control import BASE, PRIMARY, Search, resolve
from service import SPAN, Service, echo


class Credit(unittest.TestCase):
    def test_lease(self):
        frame = {"version": 8, "expires": 9, "caps": [-1, 4, 30]}
        for t in (7, 8):
            self.assertEqual(resolve(t, frame, BASE), (8, [2, 4, 10]))
        for t in (6, 9, 30):
            self.assertEqual(resolve(t, frame, BASE), (0, BASE))
        for bad in (None, {}, frame | {"caps": [True, 2, 3]}, frame | {"expires": 99}):
            self.assertEqual(resolve(7, bad, BASE), (0, BASE))

    def test_match_actual_exposure_once(self):
        learner = Search()
        f = learner.propose(0, None)
        act = {"version": f["version"], "caps": f["caps"], "routes": PRIMARY}
        measurement = echo(Service(7).window(0, act))
        for bad in ({"applied_version": 0}, {"caps": [10] * 3}, {"sample_count": 0}):
            other = Search()
            other.propose(0, None)
            other.propose(3, measurement | bad)
            self.assertEqual(other.fitness, -1)
        learner.propose(3, measurement)
        self.assertEqual(learner.fitness, measurement["score"])
        learner.propose(4, measurement | {"score": 0})
        self.assertEqual(learner.fitness, measurement["score"])

    def test_structural_floor_and_denominator(self):
        for cap in range(2, 11):
            service = Service(11)
            act = {"version": 1, "caps": [cap] * 3, "routes": PRIMARY}
            result = echo(service.window(3 * SPAN, act))
            pool = result["pools"][service.broken]
            self.assertEqual(pool["errors"], pool["sample_count"])
            self.assertEqual(pool["score"], 0)
            self.assertGreaterEqual(
                result["misses"], result["errors"] + result["rejected"]
            )
            self.assertAlmostEqual(
                result["score"], 1 - result["misses"] / result["sample_count"]
            )


class Stack(unittest.TestCase):
    def test_live_loop_scripted_mind(self):
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / "embody"
            subprocess.run(
                ["go", "build", "-o", binary, "."], cwd=run.HERE.parents[1], check=True
            )
            a, b, c = [run.trial(binary, arm, 7, False) for arm in run.ARMS]
            self.assertEqual([r["tuned"] for r in (a, b, c)], [0, 4 * SPAN, 4 * SPAN])
            self.assertEqual([r["repair"] for r in (a, b, c)], [9, None, 9])
            self.assertFalse(b["wakes"])
            self.assertEqual(b["phases"][:3], c["phases"][:3])
            self.assertEqual(len({r["overall"]["offered"] for r in (a, b, c)}), 1)
            self.assertGreater(c["phases"][3]["score"], b["phases"][3]["score"])
            self.assertTrue(all("decision" in w for w in a["wakes"] + c["wakes"]))

            def slow(binary_root, arm, env):
                original(binary_root, arm, env)
                src = "#!/bin/sh\n# when: always\n# resident: jsonl\n# owns: tune\n# every: 4\n"
                src += 'while read -r line; do echo \'{"acts":[{"version":1,"expires":2,"caps":[9,9,9]}],"expect":"t>@0"}\'; done\n'
                subprocess.run(
                    ["self", "make", "command", "learn", "slow", "--resident", "jsonl"],
                    input=src,
                    text=True,
                    env=env,
                    check=True,
                )

            original = run.setup
            with patch("run.setup", side_effect=slow):
                stale = run.trial(binary, "evo_only", 7, False)
            self.assertEqual(stale["tuned"], 2)


if __name__ == "__main__":
    unittest.main()
