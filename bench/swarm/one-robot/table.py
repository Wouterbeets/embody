"""table.py [ROOT] : scored outings side by side, from their receipts (results/ for PLAN.md, results2/ for PLAN2.md; one k<kitchen>-<body>.json each)."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("results")
BODIES = ("strung", "go", "handover", "champion", "joined")
SHORT = dict(PickPlaceCounterToSink="food in sink", TurnOnSinkFaucet="tap", TurnOnMicrowave="microwave on", StartCoffeeMachine="coffee", OpenCabinet="cabinet",
             OpenDrawer="drawer open", CloseDrawer="drawer closed", OpenMicrowave="microwave open")
got = {}
for f in ROOT.glob("k*.json"):
    k, body = re.fullmatch(r"k(\d+)-(\w+)", f.stem).groups()
    got[int(k), body] = json.loads(f.read_text())

print("| Kitchen | Body | Baskets / throws | Jobs held | Not done | Falls | Put back | Ended |\n|---:|---|---:|---:|---|---:|---:|---|")
for (k, body), r in sorted(got.items(), key=lambda x: (x[0][0], BODIES.index(x[0][1]))):
    print(f"| {k} | {body} | {r['baskets']} / {r['shots']} | {r['jobs_held']} / {r['jobs']} | {', '.join(SHORT[j] for j in r['missing']) or 'nothing'} | {r['falls']} "
          f"| {r.get('put_back', 0)} | {r['reason']}, {r['sim_s']:.0f} s |")
for body in BODIES:
    R = [r for (_, b), r in got.items() if b == body]
    if not R: continue
    print(f"\n{body}: {len(R)} kitchens, baskets {sum(r['baskets'] for r in R)} of {sum(r['baskets_wanted'] for r in R)} asked, jobs {sum(r['jobs_held'] for r in R)} "
          f"of {sum(r['jobs'] for r in R)}, falls {sum(r['falls'] for r in R)}, whole stories {sum(r['whole_story'] for r in R)}")
    for j, name in SHORT.items():
        print(f"  {name}: {sum(j not in r['missing'] for r in R)} of {len(R)}")
