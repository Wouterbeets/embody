#!/usr/bin/env python3
import json
import os
import select
import subprocess
import sys
import tempfile
import time
import unittest

WORLD = os.environ.get("SUBJECTS_WORLD") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "subjects")

FAKE_SELF = r'''#!/bin/sh
if [ "$1" = run ]; then echo "$2 start" >> "$FAKE_LOG"; sleep "$SLOW"; echo "$2 end" >> "$FAKE_LOG"; exit 0; fi
if [ "$1" = view ]; then echo '[{"subject":"pr#1","state":"requested"}]'; exit 0; fi
if [ "$1" = watch ]; then sleep 0.2; exit 0; fi
'''


class Subjects(unittest.TestCase):
    def test_a_slow_sensor_does_not_hold_back_the_states(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "bin"))
            with open(os.path.join(d, "bin", "self"), "w") as fh:
                fh.write(FAKE_SELF)
            os.chmod(os.path.join(d, "bin", "self"), 0o755)
            with open(os.path.join(d, "subjects.json"), "w") as fh:
                json.dump({"domains": [{"name": "reviews", "sense": "sense.reviews"}],
                           "sensors": [{"run": "ship.tick", "every": "1h"}], "poll": 0.2, "tick": 60}, fh)
            log = os.path.join(d, "log")
            env = dict(os.environ, EMBODY_DIR=d, PATH=os.path.join(d, "bin") + os.pathsep + os.environ["PATH"],
                       FAKE_LOG=log, SLOW="5", HC_TERMINAL_ID="t-test")
            proc = subprocess.Popen([sys.executable, "-I", WORLD], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    text=True, env=env)
            try:
                started = time.time()
                ready, _, _ = select.select([proc.stdout], [], [], 3)
                self.assertTrue(ready, "no state within 3s while the sensor sleeps 5s")
                state = json.loads(proc.stdout.readline())
                self.assertEqual((state["subject"], state["state"]), ("pr#1", "requested"))
                self.assertLess(time.time() - started, 3)
                with open(log) as fh:
                    self.assertEqual(fh.read().split("\n")[0], "ship.tick start")
            finally:
                proc.kill()
                proc.wait()


if __name__ == "__main__":
    unittest.main()
