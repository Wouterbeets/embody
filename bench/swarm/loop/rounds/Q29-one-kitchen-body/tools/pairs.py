"""pairs.py RESULTS CANDIDATE CHAMPION [SCENE]: the two bodies side by side, from the runner's result files {body}-{Task}-k{kitchen}-s{scene}-r{play}.json."""
import json, re, sys
from collections import defaultdict
from pathlib import Path

folder, one, two, scene = Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else "2000"
got = defaultdict(dict)
for p in sorted(folder.glob("*.json")):
    m = re.fullmatch(r"(\w+)-(\w+)-k(\d+)-s(\d+)-r(\d+)", p.stem)
    if m and m[4] == scene and m[5] == "1":
        d = json.loads(p.read_text())
        got[m[2], int(m[3])][m[1]] = (d["held_s"], d["guards"]["falls"], d["guards"]["invalid"])


def word(r):
    if r is None:
        return "..."
    held, falls, invalid = r
    return ("miss" if held is None else f"{held:.0f} s") + (f", {falls} fall{'s' * (falls > 1)}" if falls else "") + (f", {invalid} bad ticks" if invalid else "")


kitchens = sorted({k for _, k in got})
print("| Task | " + " | ".join(f"k{k}" for k in kitchens) + " | held |\n|" + "---|" * (len(kitchens) + 2))
for task in sorted({t for t, _ in got}):
    for name in (one, two):
        row = [got[task, k].get(name) for k in kitchens]
        print(f"| {task}, {name} | " + " | ".join(map(word, row)) + f" | {sum(r is not None and r[0] is not None for r in row)} of {sum(r is not None for r in row)} |")
both = [(k, v[one], v[two]) for k, v in got.items() if one in v and two in v]
print(f"\n{len(both)} pairs: {one} {sum(a[0] is not None for _, a, _ in both)}, {two} {sum(b[0] is not None for _, _, b in both)}")
for title, pick in ((f"only {one}", lambda a, b: a[0] is not None and b[0] is None), (f"only {two}", lambda a, b: a[0] is None and b[0] is not None)):
    print(title + ":", ", ".join(f"{t} {k}" for (t, k), a, b in both if pick(a, b)) or "none")
held = [(a[0], b[0]) for _, a, b in both if a[0] is not None and b[0] is not None]
if held:
    print(f"both held {len(held)}: mean {sum(a for a, _ in held) / len(held):.1f} s against {sum(b for _, b in held) / len(held):.1f} s")
for i, n in ((1, one), (2, two)):
    print(f"{n}: {sum(x[i][1] for x in both)} falls, {sum(x[i][2] for x in both)} bad ticks")
