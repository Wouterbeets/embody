"""What each arm is given: the sentence, the showing, the note a reader gets, and the start of the far arm."""
import json
import re
from pathlib import Path

import numpy as np

from facts import HERE, REACH, World
from climb import setup

READINGS = HERE / "readings"        # run.py points this at the shared folder

TOLD = {
    "knee": "Careful, this robot has bad knees. Past about 60 degrees they give way.",
    "rack": "Careful, the rack rolls away when you come at it from the front or from above. Come in from the side and it stays put.",
    "handle": "That handle sticks. Push it all the way down before you pull it."}
FALSE = {
    "knee": "Careful, this robot has bad hips. Past about 60 degrees they give way.",
    "rack": "Careful, the rack rolls away when you come at it from the side. Come straight in from the front and it stays put.",
    "handle": "That handle sticks. Push it all the way up before you pull it."}
OWN = "The teacher says nothing. Use your own judgement."
READ = ' Use what the teacher says, and your own judgement for the rest.'
TASK = {
    "knee": "",
    "rack": " The rack is on wheels.",
    "handle": " The point is a handle. The robot must take hold of it, pull it 10 cm toward itself to open it, and stand up again."}
EXTRA = {
    "knee": "",
    "rack": "\n| arm_out | the arm swings out sideways from the body | -20 to 70 |",
    "handle": ""}
MOVES = """

**While it holds**, the hand can make two moves: 0.8 s still, then to `move1`, then to `move2`. Each has `back` (cm toward the robot) and `down` (cm),
both measured from the handle's first position, -15 to 15. The names are `move1.back`, `move1.down`, `move2.back`, `move2.down`; all are 0 at the start.
"""

# A solution for the teacher to show. Knee: the locked-knee reach Q04 found. Handle: the same, with the hand moves written by hand.
SHOW = {"knee": np.array(REACH), "handle": np.r_[REACH, [0., 11., 14., 11.]],
        "rack": np.array(json.loads((HERE / "demo-rack.json").read_text())) if (HERE / "demo-rack.json").exists() else None}


def shown(world, rep):
    """The whole body, legs included, as a hand would leave it: 3 degrees of noise (1 cm on hand moves). Times are not shown."""
    w, rng = World(world), np.random.default_rng(9000 + rep)
    out = {}
    for n, v in zip(w.names, SHOW[world]):
        if not n.startswith("t_"):
            out[n] = float(round(v + rng.normal(0, 1. if n.startswith("move") else 3.), 1))
    return out


def far(world, rep):
    """As far from the usual start as told's reading is, in a direction that means nothing: its steps dealt out to random angles."""
    w = World(world)
    told = setup(w, json.loads((READINGS / f"{world}-told-{rep}.json").read_text()))[0]
    step = (told - w.start) / w.scale
    idx = np.array([i for i, n in enumerate(w.names) if not n.startswith("t_")])
    rng = np.random.default_rng(9500 + rep)
    new = w.start.copy()
    new[idx] += rng.permutation(step[idx]) * rng.choice((-1, 1), len(idx)) * w.scale[idx]
    return {"start": {w.names[i]: float(round(np.clip(new[i], w.low[i], w.high[i]), 2)) for i in idx}}


def table(rows, keys):
    return "\n".join(["| " + " | ".join(keys) + " |", "|" + "---|" * len(keys)] + ["| " + " | ".join(str(r[k]) for k in keys) + " |" for r in rows])


def note(world, arm, rep, file, looks=None):
    q04 = (HERE.parent / "Q04-show-and-tell" / "PROMPT.md").read_text().split("\n---\n")[1].strip()
    w = World(world)
    says = {"own": OWN, "told": f'The teacher says: "{TOLD[world]}"' + READ, "false": f'The teacher says: "{FALSE[world]}"' + READ}
    says["both"] = says["told"] + (" The teacher also set the whole robot in the poses by hand, legs included; hands are not exact, expect about 3 degrees of error. "
                                   f"The search will start from these, whatever you write in `start`: `{json.dumps(shown(world, rep))}`")
    t = q04.replace("{TEACHER}", says["own" if looks else arm]).replace("{FILE}", file)
    if world == "handle":
        t = re.sub(r"hold it there for a second, and stand up again\.", "hold it there, and stand up again.", t)
    t = t.replace(" A blind optimiser", TASK[world] + " A blind optimiser", 1)
    t = t.replace("| elbow_open | forearm lowers from level; 90 is a straight arm | -50 to 110 |",
                  "| elbow_open | forearm lowers from level; 90 is a straight arm | -50 to 110 |" + EXTRA[world])
    if world == "rack":
        t = t.replace("Each pose has six angles", "Each pose has seven angles")
    if world == "handle":
        t = t.replace("\n**What you may set.**", MOVES + "\n**What you may set.**")
    if world != "knee":
        now = json.dumps(dict(zip(w.names, np.round(w.start, 1).tolist())))
        t = t.replace("- `start`: where the search begins (default all zero, times 0.9). The optimiser first explores about 20 degrees around it.",
                      "- `start`: where the search begins. This robot can already reach such a point: by default the search starts from the motion it has, "
                      f"`{now}`. The optimiser first explores about 10 degrees (1 cm for hand moves) around the start.")
    if looks:
        first, at, total, means, attempts, last = looks
        keep = ["score", "falls", "worked", "closest_cm"] + (["point_moved_cm"] if world != "knee" else [])
        keep += ["deepest_knee_bend", "largest_trunk_lean", "lowest_pelvis", "hips_back", "weight_forward"]
        ev = [k for k in ("t", "gap", "hand", "moved", "palm", "knee", "trunk_lean", "pelvis_z", "com_x") if k in last[0]]
        t += (f"\n\n---\n**A second look.** The optimiser has used {at} of its {total} episodes, with the settings below. Look at what happened, work out why the "
              "failures fail, and write new settings. The search starts again from its current average motion with your `start` values put over it, and your advice "
              f"fades out over half of the episodes that are left. Keep, change or drop anything.\n\nSettings so far: `{json.dumps(first)}`\n\n"
              f"Current average motion: `{json.dumps(dict(zip(w.names, means)))}`\n\n"
              "Every motion tried, oldest first, each averaged over 4 trials. `score` is 0 for a fall and 1 for full success; `falls` and `worked` are out of 4. "
              "`closest_cm` is the hand's closest distance to the point." +
              (" `point_moved_cm` is how far the point itself ended from where it was." if world != "knee" else "") + "\n\n" + table(attempts, keep) +
              "\n\nThe event log of the latest failure, 10 times a second. " +
              ("`hand` is the hand minus the point (ahead, left, up) in cm, `moved` how far the point has moved in cm, " if world != "knee" else "") +
              "`gap` the hand's distance to the point in m, `palm` its position, `knee` and `trunk_lean` in degrees, `pelvis_z` and `com_x` (mass centre ahead of the ankles) in m.\n\n" +
              table(last[::2], ev) + "\n")
    assert "{" + "TEACHER}" not in t
    return t
