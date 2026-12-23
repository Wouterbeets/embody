"""Counterexamples on scratch worlds: how often each arm alone succeeds, and one traced reach. Usage: python3 -I -B trace.py KIT CONDITION WORLDS [SEED]"""
import os
import sys

sys.path[:0] = [sys.argv[1] + "/public", os.path.dirname(os.path.abspath(__file__))]
import interaction as I  # noqa: E402

cond, n = sys.argv[2], int(sys.argv[3])
rows = []
for s in range(n):
    rows.append({a: I.episode(I.policy(a), I.World(cond, f"trace-{s}")) for a in I.ARMS})
pattern = {}
for s, r in enumerate(rows):
    pattern.setdefault("".join(str(r[a]["good"]) for a in I.ARMS), []).append(s)
print(cond, "| success pattern control,A,B,AB: reaches")
for p, ss in sorted(pattern.items()):
    print(" ", p, len(ss), "first seeds", ss[:3])
pick = int(sys.argv[4]) if len(sys.argv) > 4 else next((s for p in ("1110", "1010", "0100") for s in pattern.get(p, [])), None)
if pick is not None:
    w = I.World(cond, f"trace-{pick}")
    print("trace-%d" % pick, "delays of the first late frames (ms):", [round(1000 * (f["arrival"] - f["t"])) for f in w.frames if f["t"] > 1.8][:8],
          "| capture times:", [round(f["t"], 2) for f in w.frames if f["t"] > 1.8][:8])

    for a in I.ARMS:
        w, p = I.World(cond, f"trace-{pick}"), I.policy(a)
        real, told = p.clock.when, []
        truth = {f["arrival"]: f["t"] for f in w.frames}
        p.clock.when = lambda m, now, *rest: (told.append((round(now, 2), round(1000 * (real(m, now, *rest)[0] - truth[m["arrival"]])))), real(m, now, *rest))[1]
        r = I.episode(p, w)
        print(f"  {a:8} good {r['good']} gate error {1000 * r['gate']:.1f} mm, end error {1000 * r['end']:.1f} mm, time {r['ticks'] * I.DT:.2f} s,",
              "late frames (used at s, clock error ms):", [x for x in told if x[0] > 1.05])
