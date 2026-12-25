"""The table of skills and the table of anchors.

Contract
  Inputs   skills.json beside this file; ANCHOR from each skill_*.py.
  Outputs  ANCHORS: task name -> what to look for and where it is when nothing is seen (prior in m, fixture frame of the spawn).
           load(): task name -> list of skills. "like" copies the motion of another skill; "mirror" adds the other hand's copy, id + "_m", want * 0.97.
  When     Read once, when `TaskRung` is built.
  Failure  check() raises ValueError at load: duplicate ids, an unknown step key, or a step without exactly one verb of VERBS.
  Used by  `tasks.py` (load), `task_prior.py`, `task_sight.py`, `task_approach.py`, `task_verdict.py` (ANCHORS).
  Numbers  none here: priors are in skill_*.py, motions in skills.json. KEYS lists the step keys allowed there; `manip.py` says what they mean.
"""
from __future__ import annotations

import json
from pathlib import Path

from manip import mirrored
from skill_cabinet import ANCHOR as CABINET
from skill_coffee import ANCHOR as COFFEE
from skill_drawer import ANCHOR as DRAWER
from skill_faucet import ANCHOR as FAUCET
from skill_microwave_button import ANCHOR as MICROWAVE_BUTTON
from skill_microwave_door import ANCHOR as MICROWAVE_DOOR
from skill_sink import ANCHOR as SINK

SKILLS = Path(__file__).with_name("skills.json")
KEYS = {"park", "torso", "to", "by", "probe", "arc", "hold", "t", "o", "hand", "ap", "w", "tool", "waist", "lean", "h",
        "stiff", "need", "wait", "fail", "f", "v", "at", "press", "deg", "turn", "dz", "must", "f_max", "along", "i", "sweep", "side", "dodge", "again", "lag", "slack", "lip", "bar", "hop", "bow", "tall", "keep"}
VERBS = {"park", "to", "by", "probe", "arc", "hold", "sweep"}

# task -> (eye class, companions that must be near it, prior (x, behind the front, z), needs a closer look above this z)
ANCHORS = {**DRAWER, **FAUCET, **COFFEE, **MICROWAVE_DOOR, **MICROWAVE_BUTTON, **CABINET, **SINK}


def check(skills):
    """Fail at load, not mid-reach."""
    for task, pool in skills.items():
        ids = [s["id"] for s in pool]
        if len(set(ids)) != len(ids):
            raise ValueError(f"{task}: duplicate skill ids")
        for s in pool:
            for k, step in enumerate(s["steps"]):
                if set(step) - KEYS or len(VERBS & set(step)) != 1:
                    raise ValueError(f"{s['id']} step {k}: unknown keys {set(step) - KEYS} or not exactly one verb")
    return skills


def load(path=SKILLS):
    out, raw = {}, json.loads(path.read_text())
    for pool in raw.values():               # "like": the motion of another skill, from another stance
        pool[:] = [{**next(o for o in pool if o["id"] == s["like"]), **s} if "like" in s else s for s in pool]
    for task, pool in check(raw).items():
        out[task] = [m for s in pool for m in ((s, dict(mirrored(s), want=s["want"] * 0.97)) if s.get("mirror") else (s,))]
    return out
