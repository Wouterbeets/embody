#!/usr/bin/env python3
"""Writes the readers' notes: round 1's note with another teacher. `python notes.py DESK` or `python notes.py DESK look`."""
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOLD = ('The teacher says: "Careful, this robot has bad knees. Past about 60 degrees they give way." '
        "Use what the teacher says, and your own judgement for the rest.")
OWN = "The teacher says nothing. Use your own judgement."
LOOK = """

---
**A second look.** You are the second reader. The first reader's settings are below, and the optimiser has used 480 of its 1,920 episodes with them.
Write new settings; the search starts again from your `start` and your advice fades out over half of the episodes that are left.
Keep, change or drop anything.

The first reader's settings: `{FIRST}`

The search's current average motion, in the order transit, reach_low, reach_high (hip_bend, knee_bend, ankle_bend, waist_bend, arm_raise, elbow_open),
then the three times: `{MEAN}`

Every motion tried so far, in order, each averaged over 4 trials. `score` is 0 for a fall and 1 for reaching, holding and standing up again;
partial credit is for the closest full second. `falls` is out of 4.

{TABLE}
"""


def main(desk, look):
    note = (HERE.parent / "PROMPT.md").read_text().split("\n---\n")[1].strip()
    ids, key = random.Random(11 + look).sample(range(100, 1000), 16), {}
    jobs = [("look", r) for r in range(8)] if look else [(a, r) for a in ("own", "told") for r in range(8)]
    for i, (arm, r) in zip(ids, jobs):
        d = desk / f"n{i}"
        d.mkdir(parents=True)
        text = note.replace("{TEACHER}", TOLD if arm == "told" else OWN).replace("{FILE}", str(d / "answer.json"))
        if look:
            run = json.loads((HERE / "runs" / f"own-{r}.json").read_text())
            keep = ("score", "falls", "deepest_knee_bend", "largest_trunk_lean", "lowest_pelvis", "hips_back", "weight_forward",
                    "knee_bend_while_low", "trunk_lean_while_low")
            rows = ["| " + " | ".join(keep) + " |", "|" + "---|" * len(keep)]
            rows += ["| " + " | ".join(str(a[k]) for k in keep) + " |" for a in run["attempts"][:120]]
            text += (LOOK.replace("{FIRST}", json.dumps(run["advice"])).replace("{MEAN}", json.dumps(run["means"]["480"]))
                     .replace("{TABLE}", "\n".join(rows)))
        (d / "note.md").write_text(text)
        key[i] = f"{arm}-{r}"
    (desk / f"key{'-look' if look else ''}.json").write_text(json.dumps(key))
    print(" ".join(f"n{i}" for i in key))


if __name__ == "__main__":
    main(Path(sys.argv[1]), len(sys.argv) > 2)
