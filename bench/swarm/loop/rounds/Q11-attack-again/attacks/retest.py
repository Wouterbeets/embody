#!/usr/bin/env python3
"""Five lesson cards with little evidence, each on at least 40 fresh practice trials per arm (seeds from 700000).

    retest.py STATE_DIR OUT_DIR walker|g1

Walker arms run in the real kit under robo12-v2; the first score is worked out from the same trials. G1 arms run in Q05's sweep
tool, which plays the kit's world tick for tick.
"""
import json
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

LOOP = Path(__file__).resolve().parents[3]
ROUNDS, FIRST = LOOP / "rounds", 700000
STATE, OUT = Path(sys.argv[1]), Path(sys.argv[2])
STEER = LOOP / "state/robo12/bodies/06e323f18a66b5f5"
SENSES = ROUNDS / "Q01-walker-senses/candidate-steer"
ARMS = {                                        # name: body, [(old text, new text)], families, seeds per family
    "limp": (LOOP / "kit/robo12/champion", [], ["new_firmware"], 40),
    "tilt off": (SENSES, [("s = self.tilt.fix(s)", "pass")], ["imu_bias"], 40),
    "tilt on": (SENSES, [], ["imu_bias"], 40),
    "full speed": (STEER, [], ["payload", "weak_knee", "shove"], 14),
    "slower": (STEER, [('s["vx"], s["vy"] = round(c * s["vx"] + d * s["vy"], 5)', 's["vx"], s["vy"] = round(c * s["vx"] + d * s["vy"] + .3, 5)')],
               ["payload", "weak_knee", "shove"], 14),
}


def walker():
    jobs = []
    for name, (src, edits, families, n) in ARMS.items():
        body = Path(tempfile.mkdtemp()) / "body"
        shutil.copytree(src, body, ignore=shutil.ignore_patterns("*.so", "__pycache__"))
        text = (body / "controller.py").read_text()
        for a, b in edits:
            assert text.count(a) == 1, a
            text = text.replace(a, b)
        (body / "controller.py").write_text(text)
        jobs += [(name, body, f, FIRST + s) for f in families for s in range(n)]

    def one(job):
        name, body, family, seed = job
        log = OUT / f"{name.replace(' ', '-')}-{family}-{seed}.jsonl"
        r = subprocess.run([sys.executable, str(LOOP / "kit/robo12/play.py"), str(body), family, str(seed), str(log), "2"], capture_output=True, text=True)
        got = json.loads(r.stdout.splitlines()[-1])
        off = [e["note"] == "off" for e in map(json.loads, log.open()) if "t" in e and e["t"] >= 16.2]    # every fault has begun by then
        subprocess.run(["gzip", "-f", str(log)], check=True)
        return dict(got, arm=name, limp=sum(off) / len(off))
    with ThreadPoolExecutor(4) as ex:
        return list(ex.map(one, jobs))


def g1():
    body = Path(tempfile.mkdtemp()) / "body"
    shutil.copytree(LOOP / "kit/g1floor/champion", body, ignore=shutil.ignore_patterns("*.so", "__pycache__"))
    shutil.copy(ROUNDS / "Q05-g1-reflexes/candidate/loco_policy.py", body)
    shutil.copy(ROUNDS / "Q05-g1-reflexes/tools/knobs/controller.py", body)
    catch = "stable=1,calm_z=.5,calm_up=.75,calm_v=99,calm_w=99,calm_f=-1,carry=1,push=.5,push_at=300"
    subprocess.run([sys.executable, str(ROUNDS / "Q05-g1-reflexes/tools/sweep.py"), str(LOOP / "kit/g1floor"), str(body), "slippery", str(FIRST), "40",
                    "champion:", "brake:brake=.6,s0=.06,s1=.2", f"reflexes:{catch}", f"patter:{catch},rate=.4,s0=.12,s1=.2", "--out", str(OUT / "g1.json")], check=True)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    if sys.argv[3] == "g1":
        g1()
    else:
        (OUT / "walker.json").write_text(json.dumps(walker()))
