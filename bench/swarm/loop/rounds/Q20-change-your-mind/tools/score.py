#!/usr/bin/env python3
"""Tables of the comparison. score.py ARM=GLOB [ARM=GLOB ...]   e.g.  score.py champion='results/champ-*.json' rule='results/rule14-*.json'
Reads each trial's .json and the .tgz beside it. Terms:
  repeats     a miss with the same motion and hand, the same target and the same aim, stance and crouch as an earlier miss, since the drawer last came further
  change      attempts up to and including the first one whose aim, stance, crouch or target differs on purpose from the first (switching between motions is not counted: every body does that)
  too soon    motions struck off the list that later in the same trial did bring the target along or open it
  right left  times the body gave up a target that was the right one
"""
import glob, json, math, sys, tarfile


def trial(f):
    j = json.load(open(f))
    if j.get("held_s", 0) == 0 or j.get("machine_error") or j.get("no_scene"):
        return None
    t = tarfile.open(f[:-4] + "tgz")
    ev = [json.loads(l) for l in t.extractfile("./state/events.jsonl").read().decode().splitlines()]
    truth = [json.loads(l) for l in t.extractfile("./private/truth.jsonl").read().decode().splitlines()]
    try:
        handle = [sum(c) / len(c) for c in zip(*json.load(t.extractfile("./private/target.json"))["handle"])]
    except (KeyError, ValueError):
        handle = None
    O = [e["payload"] for e in ev if e["name"] == "task.outcome"]
    M = [e["payload"] for e in ev if e["name"] == "task.miss"]
    C = [e["payload"] for e in ev if e["name"] == "task.change"]
    if O:
        keys = [(o["id"], o["target"], tuple(o["aim"]), tuple(o["stance"]), o.get("crouch", 0), o["word"] == "part") for o in O]
    else:
        keys = [(m["id"], 0, (), (), 0, False) for m in M]
    seen, repeats = [], 0
    for k in keys:
        repeats += k in seen
        seen = [] if k[-1] else [*seen, k]
    n = len(keys) + bool(j["held_s"])
    change = next((i + 1 for i, k in enumerate(keys) if k[1:5] != keys[0][1:5]), None)
    soon, struck = 0, {}
    names = [e for e in ev if e["name"] in ("task.outcome", "task.change")]
    for e in names:
        p = e["payload"]
        if e["name"] == "task.change" and p["what"] == "strike":
            struck[p["motion"]] = True
        elif e["name"] == "task.outcome" and p["word"] in ("part",) and struck.pop(p["id"].removesuffix("_m"), None):
            soon += 1
    left = sum(p["what"] == "target" and handle is not None and math.dist(p["left"], handle) < 0.15 for p in C if "left" in p)
    asked = sum(e["name"] == "task.stuck" for e in ev)
    return dict(id=j["id"], held=j["held_s"], attempts=n, repeats=repeats, change=change, soon=soon, left=left, falls=(j.get("guards") or {}).get("falls", 0), asked=asked,
                best=max(max((abs(v) for v in x["mine"].values()), default=0) for x in truth))


if __name__ == "__main__":
    for a in sys.argv[1:]:
        arm, pat = a.split("=", 1)
        R = [r for f in sorted(glob.glob(pat)) if (r := trial(f))]
        if not R:
            print(arm, "no trials"); continue
        H = [r["held"] for r in R if r["held"]]
        ch = [r["change"] for r in R if r["change"]]
        print(f"## {arm}: held {len(H)} of {len(R)}, median {sorted(H)[len(H) // 2] if H else 0:.0f} s; per trial: attempts {sum(r['attempts'] for r in R) / len(R):.1f}, repeats {sum(r['repeats'] for r in R) / len(R):.1f}, "
              f"falls {sum(r['falls'] for r in R)}; first change at attempt {sum(ch) / len(ch) if ch else float('nan'):.1f} ({len(ch)} trials); struck too soon {sum(r['soon'] for r in R)}, right target left {sum(r['left'] for r in R)}, questions {sum(r['asked'] for r in R)}")
        for r in R:
            print("  ", r["id"], f"{r['held']:.0f} s" if r["held"] else "-", {k: r[k] for k in ("attempts", "repeats", "change", "soon", "left", "falls", "asked")})
