#!/usr/bin/env python3
"""Build the two halves of Q06's tuning as kitchen bodies: halves.py CHAMPION TUNED OUT_DIR

no-arms: the waist and arm rows of the last layer and their gains are the champion's again.
old-gains: every kp and kd is the champion's again; the network's tuned output layer stays.
"""
import json
import shutil
import sys
from array import array
from pathlib import Path

champion, tuned, out = map(Path, sys.argv[1:])
IN, ACTS, LEGS = 128, 29, 12            # the last layer is ACTS rows of IN weights, then ACTS biases


def weights(body):
    w = array("f")
    w.frombytes((body / "loco_policy.bin").read_bytes())
    return w


def meta(body):
    return json.loads((body / "loco_policy.json").read_text())


for name in ("no-arms", "old-gains"):
    shutil.copytree(tuned, out / name)
    m, old = meta(tuned), meta(champion)
    if name == "no-arms":
        w, o = weights(tuned), weights(champion)
        base = len(w) - ACTS * (IN + 1)
        w[base + LEGS * IN:base + ACTS * IN] = o[base + LEGS * IN:base + ACTS * IN]
        w[-(ACTS - LEGS):] = o[-(ACTS - LEGS):]
        (out / name / "loco_policy.bin").write_bytes(w.tobytes())
        m["kp"][LEGS:], m["kd"][LEGS:] = old["kp"][LEGS:], old["kd"][LEGS:]
    else:
        m["kp"], m["kd"] = old["kp"], old["kd"]
    (out / name / "loco_policy.json").write_text(json.dumps(m) + "\n")
